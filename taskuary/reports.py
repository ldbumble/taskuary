"""Scheduled report connections: pull from the systems you already have, drop informational
rows on the timeline (never tasks). A report source = a source row with Channel='report'
and ConfigJson {"type", "title", "every_minutes"/"daily_at", ...executor keys}.

REGISTRY: type -> executor(config) -> (headline, summary). Every type in it is implemented
except the ones in PLANNED, which fail loudly so a misconfig is visible on the timeline instead
of silently absent. Building a planned type = one ~15-line function + its REGISTRY entry, and
taking it out of PLANNED - PRs welcome.
"""
import contextlib, contextvars, functools, hashlib, io, json, os, re, sqlite3, threading, time
from datetime import datetime, timedelta
from loguru import logger
from . import agentmarket, aiusage, apireads, apiwrites, spawn
from .timewords import ago_m, plural, span
from . import shipped

PLANNED = [
           # systems of record. Intacct is BUILT (see run_intacct); the rest are named because
           # the category is the question people arrive with - "does this reach our ERP / our
           # EMR" - and an empty Corporate systems group answers that worse than a list does.
           # NetSuite, SAP, Workday, ADP, Epic, Cerner and PointClickCare are BUILT now (apireads.json, 2026-11-08), as are smb_file and sftp
           'stooq']    # its CSV endpoint serves a JS proof-of-work challenge now (2026-09-08) - not reachable from REST

MAX_ROWS, BODY_CHARS, AI_CHARS = 200, 20000, 12000     # per report; override with cfg['max_rows']
# the Stripe card's reads (stripe.py), named once: REGISTRY, CARD_OF and CONNECTION_OF all list the same ten
STRIPE_TYPES = ('stripe_balance', 'stripe_balance_transactions', 'stripe_charges', 'stripe_payments', 'stripe_payouts', 'stripe_refunds',
                'stripe_disputes', 'stripe_customers', 'stripe_subscriptions', 'stripe_invoices')
# The Morning digest's data is the whole window (digest.gather: ~30K on an ordinary weekday), not a table of rows. Under
# AI_CHARS the model read the asks and the threads and never saw the standing verdicts, open work, finished work or what
# the assistant already raised - and briefed as if none of it existed (2026-10-13).
DIGEST_AI_CHARS = 80000
# What separates a report's CONCLUSION from the evidence under it. Defined once because two
# places must agree on it: the composer writes it, and the routing judge cuts at it.
RAW_MARK = '\n\n--- raw data ---\n'
SUMMARY_TOKENS = 1500     # a report summary is prose, not a triage verdict - give it room
# what a run's record keeps of what its model read: 30,000 cut the Advisor's look short once it moved to the normal model (the owner,
# 2026-11-24) - four times that, as its ceiling rose (lookout.RUN_TOKENS)
INPUTS_KEPT = 120_000


def row_limit(cfg):
    """(limit, is it YOURS). The default is a safety net, not a number anybody chose - and
    the headline has to say which one it was, or "capped at 200" points the owner at a
    setting they never made and cannot find."""
    n = cfg.get('max_rows')
    if not n: return MAX_ROWS, False
    # ...as an agent's call sends it, "50" or "50.0"; "all" was Python's "invalid literal for int()"
    try: return max(1, int(float(str(n).strip()))), True
    except (TypeError, ValueError, OverflowError): raise ValueError(f'max_rows is a number of rows - not {n!r}') from None


# A DASHBOARD keeps the rows, not a summary of them: the 20K body cap is the AI pass's budget, and cut at it a chart drew a
# fifth of the month. Inside wide_rows() the body is every row the limit allowed (dashboards.collect).
_WIDE = contextvars.ContextVar('report_wide_rows', default=False)
WIDE_CHARS = 2_000_000


@contextlib.contextmanager
def wide_rows():
    tok = _WIDE.set(True)
    try: yield
    finally: _WIDE.reset(tok)


def rows_out(rows, limit, unit='rows', mine=True, how='set "max rows" on this source'):
    """(headline, body) from executor rows, SAYING SO when the result was cut. A silent cap
    made the AI describe 20 rows of a TOP 500 query as 'all of them' - fetch one extra row
    and the headline can tell the truth instead."""
    # ...a write's one row is its count (db.odbc_rows): "1 row" over an approved INSERT read as one row back, whatever it changed
    from .db import AffectedRows, CapturedWrite
    if len(rows) == 1 and isinstance(rows[0], CapturedWrite):
        return 'SQL write captured, not run', ''
    if len(rows) == 1 and isinstance(rows[0], AffectedRows):
        n = rows[0]['rows_affected']
        if n is None: return 'Row count unavailable', json.dumps(rows[0])
        return f"{n} row{'s' * (n != 1)} changed", json.dumps(rows[0])
    more = len(rows) > limit
    rows = rows[:limit]
    why = (f'capped at {limit}' if mine else f'capped at the default {limit}') + f' — {how} to see more'
    # one row is "1 row", one sign-in "1 sign-in": the unit's first word loses its plural s ("1 rows" was every one-row report)
    w, _, rest = unit.partition(' ')
    one = (w[:-1] if len(rows) == 1 and w.endswith('s') and not w.endswith(('ss', 'ings', 'ies')) else w) + (f' {rest}' if rest else '')
    body, cut = _cut('\n'.join(json.dumps(r, default=str) for r in rows))
    return f'{len(rows)} {one}' + (f' ({why})' if more else '') + (f' ({cut})' if cut else ''), body


def _cut(text: str, room: int = 0) -> tuple:
    """(the whole lines of `text` that fit the report's cap, less `room`, and what says the cut - '' when it is all there). Cut mid-line
    and unsaid, a report read as all of it and its last row as no JSON."""
    cap = (WIDE_CHARS if _WIDE.get() else BODY_CHARS) - room
    if len(text) <= cap: return text, ''
    kept = text[:nl] if (nl := text.rfind('\n', 0, cap)) > cap // 2 else text[:cap]
    return kept, f'cut at {len(kept):,} of {len(text):,} characters - narrow the query to see the rest'


def json_body(data) -> str:
    """A JSON answer as a body. A list is one item per line, as rows_out writes rows: a dashboard reads each line as a row and a cut
    loses only the tail. Pretty-printed and cut at the report's cap, a 500-item answer lost every row (a cut list is no JSON, and
    no line of an indented one is a whole item) while its headline still said 500."""
    body, cut = _cut('\n'.join(json.dumps(r, default=str) for r in data) if isinstance(data, list) else json.dumps(data, indent=1, default=str), 200)
    return body + (f'\n…[{cut}]' if cut else '')


def ro_sqlite(path: str):
    """A report READS a database, so open it so that it can do nothing else: the query is whatever
    the spec says, and DDL autocommits - a metric spec that said DROP TABLE dropped it (audit 2026-09-02)."""
    from pathlib import Path
    p = Path(path).expanduser().resolve()
    if is_taskuary_private(p): raise RuntimeError(NOT_A_SOURCE)
    return sqlite3.connect(f'{p.as_uri()}?mode=ro', uri=True)


# Files that ARE the install: a sqlite/local_file tool pointed here dumps connector.Secret.
# Subfolders (scratch, attachments, exports) are ordinary data and stay readable.
#
# PATTERNS, not names. Exact names blocked taskuary.db while `taskuary.db-wal` (the same rows,
# mid-write), four `taskuary.db.bak-*` copies, `config.before-cli-connections.toml` and the
# rotated `taskuary.<date>.log` files sat open beside it - every one of those is on a live
# install today, and each holds what the blocked name holds (review of #47).
_PRIVATE_HOME = ('taskuary.db*', 'config*.toml', '*.token', 'taskuary*.log')
NOT_A_SOURCE = "Taskuary's own files and the places sign-ins are kept are not a report source"


def is_taskuary_private(path) -> bool:
    """True for the install's own credential files, not for a file the owner dropped alongside them - and for the places sign-ins are kept
    (floor.signin: ~/.ssh, ~/.aws, .git-credentials ...), the one list every road reads: the shell and the file tools never read them, and a
    local_file, sqlite or database card pointed there read them as a report source (the permission audit, 2026-12-06)."""
    from fnmatch import fnmatch
    from pathlib import Path
    from . import config, floor
    if floor.signin(path): return True
    p = Path(path).expanduser().resolve()
    root = config.home().resolve()
    if p == root: return True
    try: rel = p.relative_to(root)
    except ValueError: return False
    return any(fnmatch(rel.parts[0], pat) or fnmatch(p.name, pat) for pat in _PRIVATE_HOME)


# What a request body may NOT override on a saved card: where the credentials go. resolve_cfg lets
# the body win so a source can say which query/path/object - but base_url, account or server in an
# agent's tool call sent the card's token to a host of the agent's choosing (audit 2026-09-02).
CONNECTION_KEYS = frozenset({'base_url', 'site', 'account', 'gateway', 'server', 'host', 'database', 'username', 'password',
                             'token', 'api_key', 'app_key', 'client_id', 'client_secret', 'tenant_id', 'subscription_id',
                             'region', 'access_key', 'secret_key', 'sender_id', 'sender_password', 'company_id', 'user_id',
                             'user_password', 'realm_id', 'connection_string', 'url', 'endpoint', 'bridge_url', 'connector_id',
                             # ...and WHERE THE FILES ARE (files.py). Same lesson one connector later:
                             # a tool call carrying its own share/root would walk straight out of the
                             # folder the owner configured, which is the whole authority of those cards.
                             'share', 'root', 'port', 'hostkey', 'private_key',
                             'max_cost', 'task_budget',      # ...and what an Agent tools card lets a call and a task spend: his numbers, never the caller's
                             'vault',       # ...and an Obsidian card's folder: a call naming its own read any folder's notes as that card

                             '_card',       # a tracker's whole card, secret and all (trackers.connection) - only ever the saved one
                             # ...and where a keyed read's sign-in goes (apireads.json, nosql.py, 2026-11-08): a tool call naming its own token URL,
                             # tenant or connection string would carry the card's secret to an address the owner never typed
                             'conn_str', 'uri', 'user', 'token_url', 'kid', 'subdomain', 'environment', 'access_token', 'consumer_key',
                             'consumer_secret', 'token_id', 'tenant', 'org_uuid', 'cert_file', 'key_file',
                             # ...and WHAT PROGRAM a card starts (mcp.py's stdio server): an agent's `cmd`/`env` replaced the owner's
                             # server with a command of its choosing, spawned to list its tools before any gate (2026-11-18)
                             'cmd', 'env',
                             # ...and a SQL Server card's other ways to say where (mssql.py, round 5): a tool call's `dsn` opened any database
                             # file on this computer - Taskuary's own, every card's secret in it - and `driver` or `auth` rewrote the string
                             'dsn', 'driver', 'auth'}
                            # ...and a keyed API card's address kept under a name of its own (apireads.json `host_field`: Shopify's `shop`):
                            # a tool call naming its own shop sent the card's token to a host of the caller's choosing
                            | {r['host_field'] for r in apireads.table().values() if r.get('host_field')})
# ...save where one of those names is the executor's WHAT: a page reader's `url` is the page it reads (its key goes to its own provider,
# never there) - stripped, run_system {"type": "reader", "url": ...} answered "no url to read" every time
# ...and a QuickBooks bill's `account` is the expense account it posts to: stripped, every agent's bill answered "no expense account given"
ASKED = {'aws': {'region'}, 'reader': {'url'}, 'firecrawl': {'url'}, 'scrapingbee': {'url'}, 'quickbooks_bill': {'account'}, 'quickbooks_expense': {'account'}}
# ...and the other way: where a name that is a WHAT elsewhere (a Redis or Robinhood call's `args`) is the card's own place - an MCP stdio
# server's `args` are its command line; the tool's own arguments are `tool_args`
PLACED = {'mcp': {'args'}, 'reader': {'reader_backend'}}
def query_only(body: dict) -> dict:
    """The body minus every connection field - what an agent may say about a tool call. `_write` goes too: whether a
    query may commit is the card's Authority (tools/run) or the owner's approval, never the caller's say-so."""
    t = str((body or {}).get('type') or '')
    keep, drop = ASKED.get(t, set()), PLACED.get(t, set())
    return {k: v for k, v in (body or {}).items() if (k not in CONNECTION_KEYS or k in keep) and k not in drop and k not in ('_write', '_hand')}


def as_taken(cfg: dict, must: bool = False) -> dict:
    """A CALL AS ITS EXECUTOR TAKES IT, made so once, where it comes in - before it is judged, proposed or run (tools/run, a card's raise):
    its code under the one field its executor runs (databases.with_statement; `must`: a card with none is no card), and each field its
    type takes as an object or a list (docsync.tool_fields, the catalogue its manual is written from) given as one. Sent as that object's
    JSON text it is read as the object; text that is no such JSON is refused by its field's name: ValueError. (The
    replay, 2026-12-09: `params` sent as JSON text reached the executor and came back as a Python function's name, three times a turn.)"""
    from .databases import RUNS, with_statement
    from .docsync import tool_fields
    cfg = with_statement(cfg, must) if (t := (cfg or {}).get('type')) in RUNS else dict(cfg or {})
    for k, kind, _ in tool_fields(t)[1] if t in REGISTRY else ():
        if kind not in ('object', 'list') or not isinstance(v := cfg.get(k), str) or not v.strip(): continue
        try: got = json.loads(v)
        except ValueError: got = None
        if not isinstance(got, dict if kind == 'object' else list):
            raise ValueError(f"`{k}` is {'an object' if kind == 'object' else 'a list'}, and was given as text that is not one")
        cfg[k] = got
    return cfg


def run_sqlite(cfg):
    """{"db": "path.db", "query": "SELECT ...", "max_rows": 200} - the local-first database report."""
    cx = ro_sqlite(cfg['db']); cx.row_factory = sqlite3.Row
    lim, mine = row_limit(cfg)
    rows = [dict(r) for r in cx.execute(cfg['query']).fetchmany(lim + 1)]
    cx.close()
    return rows_out(rows, lim, mine=mine)


def run_mssql(cfg):
    """{"query": "SELECT TOP 5 name FROM sys.tables", "max_rows": 200} - one T-SQL batch on the server and database the card names, run by
    Taskuary signed in as the card says (Windows sign-in: as the owner); its rows come back. A read runs at once; a batch that changes anything
    (an INSERT, a CREATE, a BACKUP) is a card that runs at his press. The connection ("server", "database", "auth", "username", "password",
    "driver") is the card's, set on the Connections tab - see mssql.py."""
    from .mssql import run_report
    return run_report(cfg)


def run_intacct(cfg):
    """{"object": "GLENTRY", "fields": [...], "filters": [["BATCH_DATE", ">=", "08/01/2026"]],
    "max_rows": 200} - one readByQuery against Sage Intacct. The five credentials live on the
    Intacct card; a report carries only what it is asking for.

    Leave "fields" out and every field on the object comes back, which is the right default for
    a list somebody wants to eyeball and the wrong one for GL detail - so say which columns you
    want when the object is wide."""
    from .intacct import query
    obj = (cfg.get('object') or '').strip()
    if not obj: raise RuntimeError('no Intacct object set - e.g. GLENTRY, APBILL, VENDOR, LOCATION')
    lim, mine = row_limit(cfg)
    rows = query(cfg, obj, cfg.get('fields'), cfg.get('filters'), limit=lim + 1, order=cfg.get('order'))
    return rows_out(rows, lim, mine=mine)


def run_intacct_fields(cfg):
    """{"object": "APBILL"} - what the object actually HAS in this company, custom fields and
    all. It is a report in its own right (schedule it and a new custom field shows up on the
    timeline), and it is what the composer reads before writing an Intacct report."""
    from .intacct import fields_of
    obj = (cfg.get('object') or '').strip()
    if not obj: raise RuntimeError('no Intacct object set')
    lim, mine = row_limit(cfg)
    return rows_out(fields_of(cfg, obj), lim, unit='fields', mine=mine)


def run_intacct_create(cfg):
    """{"object": "APBILL", "record": {"VENDORID": "V100", "WHENCREATED": "09/01/2026",
    "APBILLITEMS": [{"ACCOUNTNO": "6120", "AMOUNT": "412.50"}]}} - create one record.

    A WRITE. The Intacct card ships at scope `read`, so an agent cannot run this directly: it
    PROPOSES it (TASKUARY-PROPOSE run_tool) and the owner approves it on the task."""
    from .intacct import create
    out = create(cfg, (cfg.get('object') or '').strip(), cfg.get('record') or cfg.get('fields'))
    return f"{out['object']} created — key {out['key'] or '(none returned)'}", json.dumps(out, indent=1, default=str)


def run_intacct_update(cfg):
    """{"object": "APBILL", "record": {"RECORDNO": "1042", "DESCRIPTION": "corrected memo"}} -
    change one existing record. The record must name itself (RECORDNO, or the object's own id).
    A WRITE, gated exactly like run_intacct_create."""
    from .intacct import update
    out = update(cfg, (cfg.get('object') or '').strip(), cfg.get('record') or cfg.get('fields'))
    return f"{out['object']} {out['key'] or ''} updated".replace('  ', ' '), json.dumps(out, indent=1, default=str)


def run_metric(cfg):
    """{"name": "<metric>", "scope": "<what names one row>", "period": "2026-07"} - ONE certified number.

    This is the semantic layer's front door (semantic.py): the metric's definition was proved
    against numbers the owner already knew, so the answer is the company's number and not a
    plausible one. A metric that is not verified refuses rather than answering.
    """
    from . import semantic
    st = cfg.get('store')
    if st is None: raise RuntimeError('the metric tool reads the saved definitions - it needs the store')
    name = (cfg.get('name') or cfg.get('metric') or '').strip()
    if not name: raise RuntimeError('which metric? e.g. {"type": "metric", "name": "<metric>", "scope": "<what names one row>", "period": "2026-07"}')
    r = semantic.resolve(st, name, cfg.get('scope'), cfg.get('period'))
    head = f"{r['label']} · {r.get('scope') or 'all'} · {r.get('period') or 'all time'} = {r['value']:,.2f}"
    body = (f"{head}\n\n{r['definition']}\n\nVerified {r.get('verifiedAt') or ''} · {r['rows']} row(s) from "
            f"{r['object']} · filters {json.dumps(r['filters'])}")
    return head, body


def run_metric_check(cfg):
    """{"name": "<metric>"} or {} for all of them - re-prove the definitions against their known
    numbers. Scheduled, this is the tripwire: a chart-of-accounts change stops reconciling and
    the metric is demoted to broken on the timeline instead of quietly returning a wrong figure."""
    from . import semantic
    st = cfg.get('store')
    if st is None: raise RuntimeError('the metric check reads the saved definitions - it needs the store')
    name = (cfg.get('name') or '').strip()
    rows = [st.metric_by_name(name)] if name else st.list_metrics()
    if not rows or rows == [None]: raise RuntimeError(f'no metric called {name!r}' if name else 'no metrics defined yet')
    out, bad = [], 0
    for m in rows:
        r = semantic.check(st, m['MetricId'], cfg.get('actor') or 'schedule')
        bad += r['status'] != 'verified'
        out.append(f"{r['status'].upper():9} {r['name']} — {r['passed']}/{r['of']} known numbers reconcile"
                   + (f" · {r['note']}" if r['note'] else ''))
        out += [f"    {x['scope']} {x['period']}: expected {x['expected']:,.2f}, got "
                + (f"{x['got']:,.2f} (off {x['off']:,.2f})" if x.get('got') is not None else f"ERROR {x.get('error')}")
                for x in r['results'] if not x['pass']]
    head = (f"{len(rows) - bad}/{len(rows)} metric(s) still reconcile"
            + (f" · {bad} need attention" if bad else ''))
    return head, '\n'.join(out)


FAILED_MARK = 'VERDICT: failed:'
_FAILED_LINE = re.compile(r'^[ \t>*_`]*VERDICT\s*:\s*failed\s*:\s*(.*?)[ \t*_`]*$', re.I)


def agent_failed(out: str) -> tuple:
    """(why, body) - the agent's own failure verdict and the answer without it; why is '' for a run that worked.

    Only the LAST non-blank line counts: an agent quoting the contract back mid-report has not failed."""
    lines = str(out or '').rstrip().splitlines()
    m = _FAILED_LINE.match(lines[-1]) if lines else None
    if not m: return '', str(out or '').strip()
    return (m.group(1).strip() or 'the agent said the run failed'), '\n'.join(lines[:-1]).strip()


# THE RESULT LEADS (the owner, 2026-09-25: "don't care what happened ... main report should be the result"):
# a trending report opened with a table of the fetches and searches it made, and the list itself came second
# THE AGENT SAYS WHEN IT FAILED (the owner, 2026-10-11: "everything should be ai"): a phrase list used to
# decide that an answer mentioning "rate limit" or "unable to fetch" was the story of a failed run, and a
# real short report about a vendor's rate limits filed as FAILED. The agent knows whether it reached its source.
AGENT_SYSTEM = shipped.prompt('reports-agent', failed_mark=FAILED_MARK)


def _outline(body: str) -> str:
    """Section headings and table header rows of a report body - the shape without the content."""
    out, lines = [], (body or '').splitlines()
    for i, l in enumerate(lines):
        s = l.strip()
        if s.startswith('#'): out.append(s)
        elif s.startswith('|') and i + 1 < len(lines) and set(lines[i + 1].strip()) <= set('|-: ') and '-' in lines[i + 1]: out.append(s)
    return ' / '.join(out[:24])


# Where a path starts in the owner's own instruction - a drive letter, ~ or / - and what cannot be in one. Structure only: which
# run of words after it is a file is the disk's to say (named_paths).
_PATH_START = re.compile(r'(?<![\w:/\\.~-])(?:[A-Za-z]:[\\/]|~[\\/]|/(?=[\w.]))')
_PATH_END = re.compile(r"""[\n"'`<>|*?]""")


def named_paths(text: str) -> list:
    """The files and folders a report's instruction names by their full path, as the disk has them. A path may have spaces in it
    ("C:/Exports/Payworth export.csv is yesterday's"), so from each start the longest run of words that exists is the path."""
    from pathlib import Path
    def real(s):
        try:
            p = Path(s.strip().rstrip('.,;:)')).expanduser()
            return p.resolve() if p.is_absolute() and p.exists() and p != Path(p.anchor) else None
        except (OSError, RuntimeError, ValueError): return None
    text, out = str(text or ''), []
    for m in _PATH_START.finditer(text):
        end = _PATH_END.search(text, m.start())
        words = text[m.start():end.start() if end else len(text)].split(' ')[:12]
        if (p := next((r for n in range(len(words), 0, -1) if (r := real(' '.join(words[:n])))), None)): out.append(p)
    return list(dict.fromkeys(out))


def report_folder():
    "Where a report's agent runs when its report names no folder: its own, outside Taskuary's home (one per home, as origin.stranger_path)."
    import tempfile
    from pathlib import Path
    from . import config
    tag = hashlib.sha256(os.path.normcase(os.path.realpath(config.home())).encode()).hexdigest()[:8]
    return Path(tempfile.gettempdir()).resolve() / 'taskuary-report' / tag


def web_reads(cfg: dict, text: str = '') -> dict:
    """WHAT A REPORT'S AGENT MAY READ WHEN IT CAN ALSO REACH THE WEB (clis.CONFINE, the owner 2026-11-15): `roots` - the folder the
    report runs in and every file or folder its instruction names by path (`text`: the prompt and the skill, the owner's own words);
    `never` - Taskuary's own folder and where sign-ins are kept (floor.kept_secret), named or not; `folder` - where it runs when the
    report names none. One rule, said to each CLI in its own flags where it has them (clis.CONFINE)."""
    from pathlib import Path
    from . import floor
    never = floor.kept_secret()
    inside = lambda p: any(p == n or n in p.parents for n in never)
    cwd = Path(cfg['cwd']).expanduser() if cfg.get('cwd') else None
    roots = [p for p in dict.fromkeys([*([cwd.resolve()] if cwd and cwd.exists() else []), *named_paths(text)]) if not inside(p)]
    return {'roots': roots, 'never': never, 'folder': report_folder()}


def reads_said(reads: dict) -> str:
    "The rule as the agent is told it, so a refused read is something it can act on: say which file, never try another way."
    where = ', '.join(str(p) for p in reads['roots']) or 'none on this computer'
    return (' FILES: this run can reach the web, so it reads files only where this report names them - '
            f"{where} - and the folder it runs in; never Taskuary's own folder or a place sign-ins are kept. A read anywhere else is "
            'refused: do not try it another way. Go on with what you can read, and say in the report which file you needed and that '
            "the owner can name its full path in this report's instruction.")


def run_agent(cfg):
    """{"skill": "weekly-user-review", "prompt": "...", "cwd": "C:/repo", "model": "..."} -
    the AI itself as the source: the AI Settings names runs your saved
    SKILL (a slash command - "/weekly-user-review") and/or a prompt, on the schedule, and what it
    answers is the report. "cwd" is optional: a project-level skill lives in its repo, a user-level
    one runs from anywhere. The AI summary pass is usually unnecessary - the agent already wrote prose.

    This is the "run my Claude skill every Monday" report: the agent researches, reads the systems
    it has tools for, and files what it found onto the Timeline like any other report."""
    from .llm import make_cli_llm, _scrub
    store = cfg.get('store')
    if store is None: raise RuntimeError('the agent source needs the store (run it through the reports pipeline)')
    skill, prompt = str(cfg.get('skill') or '').strip().lstrip('/'), str(cfg.get('prompt') or '').strip()
    if not skill and not prompt: raise RuntimeError('give the agent a skill (/name) or a prompt - or both')
    # A workflow is not a code change, so the CODING agent is the wrong thing to fall back to (the
    # owner, 2026-09-10: a workflow is not code, so it should not always go to the coding agent). An unnamed
    # workflow runs on the default brain - a CLI tool.
    from . import agents as hub_agents
    # the CLI it names (an old report's `agent`, saved when it named a brain), else the one resolver's (agents.resolve_brain) - and with no
    # CLI at all, the AI connection there is: an install with only an API card runs its reports too (the owner, 2026-10-21)
    own = str(cfg.get('agent') or '').strip()
    pick = f'cli:{own}' if own in dict(hub_agents.connection_brains(store)) else hub_agents.resolve_brain(store, 'coding')
    name = pick[4:] if pick.startswith('cli:') else ''
    # Agent-backed reports are read-only even when their source lives in a repository folder.
    # Only the Workflows door persists this explicit grant; executor type alone grants nothing.
    writes = cfg.get('access') == 'write'
    # Long workflows promoted from an assistant conversation live in Taskuary's neutral skill
    # store. Expand them into the prompt so one skill works through Claude, Codex, Gemini, or any
    # custom CLI. A skill that is not there remains the provider's normal `/skill-name` command.
    owned = None
    if skill:
        from . import skills
        owned = skills.read(skill)
    # ...and a run that only looks can look at the web as well, so the files it may open are the report's own (web_reads): the
    # folder it names and the paths its prompt and skill name - which is why the skill is read ahead of the brain
    reads = None if writes else web_reads(cfg, f'{prompt}\n{owned or ""}')
    llm = None
    if name:
        # ...what it is asked scrubbed, as every brain's is (llm._Scrubbed): a CLI's instructions go by a road of their own, past run_cli's
        try: llm = _scrub(make_cli_llm(store, name, cfg.get('model') or None, cwd=cfg.get('cwd') or None,
                                       cli_tools=writes, read_only=not writes, research=not writes, reads=reads))
        except hub_agents.NoAI: llm = None
    if llm is None:
        api = pick if pick.startswith('connector:') else hub_agents.resolve_brain(store, 'general')
        if api.startswith('connector:'):
            from .llm import build_llm
            llm = build_llm(store, pick=api, model=cfg.get('model') or None, research=True, job='report')
            name = name or 'your AI connection'
    if llm is None:
        from . import words
        raise RuntimeError(f"{hub_agents.NO_AI} to run this report - connect one on {words.name('ai_apps')}")
    ask = (f'TASKUARY SKILL /{skill}\n\n{owned}\n\nRUN INPUT\n{prompt}' if owned is not None
           else (f'/{skill}' + (' ' if prompt else '') if skill else '') + prompt)
    # Two runs twenty minutes apart came back as two different documents - 106 lines with a
    # fast-risers table, then 83 lines in another shape. A fresh agent has no memory of the last
    # run, so the last run's SHAPE (headings, table columns - never the content) rides along.
    prev = store.last_report(cfg.get('title') or '') if cfg.get('title') else None
    shape = _outline((prev or {}).get('BodyText'))
    if shape: ask += ('\n\nSTRUCTURE: keep the sections, their order and the table columns of the previous run of this '
                      'report so runs stay comparable - change only the content - except that the result always comes first '
                      f'and how you got it last. Previous outline: {shape}')
    # ...said only to a brain that is kept to it: an API connection has no file tool on this road (llm.make_llm), and a CLI that
    # cannot be kept to a list (clis.CONFINE) is not told it is
    told = AGENT_SYSTEM + (reads_said(kept) if (kept := getattr(llm, 'kept_to', None)) else '')
    with aiusage.asking('reports.agent'): out = str(llm(told, ask) or '').strip()
    if not out: raise RuntimeError(f'{name} answered nothing')
    why, out = agent_failed(out)
    # an answer ABOUT a failed run is not a report - file it as FAILED, the way the timeout and the
    # rate limit already do, instead of putting an apology on the timeline and through triage
    if why: raise RuntimeError(f'{name} could not run this report ({why}) - it answered: {out[:300]}')
    if not out: raise RuntimeError(f'{name} answered nothing')
    what = f'/{skill}' if skill else 'a prompt'
    return f'{name} ran {what} - {len(out.splitlines())} lines', out[:BODY_CHARS]


def run_rest(cfg):
    """{"url", "headers", "path": "a.b"} - GET a JSON endpoint, dot-path into it.

    Through webguard, because the same executor is reachable from POST /api/tools/run: the URL
    can come from an AGENT, whose context is full of mail this codebase calls data and never
    instructions. See webguard for what a fetch to 169.254.169.254 would otherwise be."""
    from . import webguard
    r = webguard.get(cfg['url'], headers=cfg.get('headers') or {})
    r.raise_for_status()
    data = r.json()
    for k in (cfg.get('path') or '').split('.'):
        if k: data = data[int(k)] if isinstance(data, list) else data.get(k)
    return (plural(len(data), 'item') if isinstance(data, list) else 'ok'), json_body(data)


def run_graphql(cfg):
    """{"url", "query", "headers", "path": "a.b"} - POST a GraphQL query, dot-path into its data.

    Guarded like run_rest: the URL can come from an AGENT, whose context is full of mail this
    codebase calls data and never instructions. A redirect is not followed - checking the
    original URL and then following a 302 would hand the request to whatever the redirect names."""
    import requests
    from . import webguard
    webguard.check_url(cfg['url'])
    r = requests.post(cfg['url'], json={'query': cfg['query']}, headers=cfg.get('headers') or {},
                      timeout=30, allow_redirects=False)
    if r.is_redirect: raise RuntimeError(f'{cfg["url"]} redirected - not followed')
    r.raise_for_status()
    payload = r.json()
    # GraphQL reports failures in a 200 body. Returning the empty data object would file "ok"
    # and an empty summary, which is exactly the silent absence PLANNED exists to prevent.
    if payload.get('errors'):
        raise RuntimeError(f'GraphQL errors: {json.dumps(payload["errors"], default=str)[:500]}')
    data = payload.get('data') or {}
    for k in (cfg.get('path') or '').split('.'):
        if k: data = data[int(k)] if isinstance(data, list) else data.get(k)
    return (f'{len(data)} items' if isinstance(data, list) else 'ok'), json_body(data)


def run_rss(cfg):
    """{"url"} - latest titles from an RSS/Atom feed. Guarded like run_rest: same reason."""
    from . import webguard
    xml = webguard.get(cfg['url']).text
    titles = re.findall(r'<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>', xml)[1:11]
    return f'{len(titles)} new items', '\n'.join(f'- {t}' for t in titles)[:4000]


def winrm_argv(host, script=None):
    """PowerShell argv + env so host/script never sit inside -Command (audit 2026-09-16).

    The remote ScriptBlock is still the owner's script - that is the point of the card. What
    this stops is a host like `box; calc` or a script that closes `}}` and runs locally."""
    env = {**os.environ, 'TQ_WINRM_HOST': str(host or '')}
    if script is None:
        cmd = ('Test-WSMan -ComputerName $env:TQ_WINRM_HOST -ErrorAction Stop | Out-Null; '
               'Invoke-Command -ComputerName $env:TQ_WINRM_HOST -ScriptBlock { $env:COMPUTERNAME }')
    else:
        env['TQ_WINRM_SCRIPT'] = str(script)
        cmd = ('Invoke-Command -ComputerName $env:TQ_WINRM_HOST '
               '-ScriptBlock ([scriptblock]::Create($env:TQ_WINRM_SCRIPT))')
    return ['powershell', '-NoProfile', '-NonInteractive', '-Command', cmd], env


def run_winrm(cfg):
    """{"host", "script"} - run PowerShell ON a remote Windows box (WinRM / PS remoting,
    your current Windows credentials) and report its output. A box you can RDP into is
    usually domain-joined and WinRM-reachable already; if not, run Enable-PSRemoting on
    it once (elevated)."""
    host, script = cfg['host'], cfg['script']
    argv, env = winrm_argv(host, script)
    p = spawn.run(argv, env=env, capture_output=True, text=True, encoding='utf-8',
                  errors='replace', timeout=180)
    if p.returncode != 0: raise RuntimeError((p.stderr or p.stdout or 'remote run failed')[:500])
    out = (p.stdout or '').strip()
    return f'{len(out.splitlines())} lines from {host}', out[:BODY_CHARS]


# RULES AS CODE (the owner, 2026-11-10: a routine whose rules are "deterministic ... coded into python", run by the routine, with AI
# reading what comes out - and "if they have python script they can tell you run python script on this data every day"). A rule that is
# the same every time is a script the owner read and saved, run by plain code; only the reading of its output is a model's.
# WHAT RUNS IS WHAT WAS SAVED: `script` and `path` never take a token (flow.CODE_KEYS) - what a step read reaches the script as its
# stdin and nothing else - and a repair that would change either waits for the owner (flow.targets). No agent can call it: the type
# has no connection card, and /api/tools/run runs nothing without one.
SCRIPT_TIMEOUT, SCRIPT_MAX_TIMEOUT, SCRIPT_ERR_LINES = 120, 900, 8
_NOT_THE_CHILDS = ('TASKUARY_', 'TQ_', '_PYI', '_MEI', 'PYTHONPATH', 'PYTHONHOME', 'PYTHONSTARTUP')


def script_python() -> list:
    "The interpreter a script runs on: this one - or, from the sealed app, the Python on this computer."
    import shutil, sys
    if not getattr(sys, 'frozen', False): return [sys.executable]
    for name, args in (('python', []), ('python3', []), ('py', ['-3'])):
        if exe := shutil.which(name): return [exe, *args]
    raise RuntimeError('running a script needs Python installed on this computer (python.org) - none was found')


def script_env() -> dict:
    "The child's environment: the computer's own, with nothing Taskuary put there (its home, its tokens, its app's paths)."
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(_NOT_THE_CHILDS)}


def script_file(path) -> 'Path':
    "The owner's own script, where it may be run from: a .py file on this computer, never one kept in Taskuary's home or its install."
    from pathlib import Path
    from . import config
    p = Path(str(path)).expanduser().resolve()
    if not p.is_file(): raise RuntimeError(f'{p} is not a file on this machine')
    if p.suffix.lower() != '.py': raise RuntimeError(f'{p.name} is not a Python script (.py)')
    own = (config.home().resolve(), Path(__file__).resolve().parent)
    # ...mail's attachments and every agent's scratch land under the home: a file there is not the owner's own script
    if any(p == r or r in p.parents for r in own): raise RuntimeError("a script kept in Taskuary's own folders is not run - keep it in a folder of yours")
    return p



def script_rows(out: str):
    "The rows a script printed - a JSON array of objects, JSON lines, or a delimited table with a header - else None: it printed text."
    import csv
    text = out.strip()
    if text[:1] in '[{':
        try:
            data = json.loads(text) if text[0] == '[' else [json.loads(l) for l in text.splitlines() if l.strip()]
            if data and all(isinstance(r, dict) for r in data): return data
        except ValueError: pass
        return None
    lines = text.splitlines()
    if len(lines) < 2: return None
    try: delim = csv.Sniffer().sniff(text[:4000], delimiters=',;\t|').delimiter
    except csv.Error: return None
    n = lines[0].count(delim)
    return _rows_from_text(text, delim) if n and all(l.count(delim) >= n for l in lines[1:20] if l.strip()) else None


def code_in(cfg) -> list:
    """Every script, and script file, a report's or a routine's config would run. Only the owner's own save in the editor - where they
    read it - adds or changes one: never the Assistant's hands (server._run_kind), never a repair by itself (flow.targets)."""
    cfg = cfg if isinstance(cfg, dict) else {}
    parts = [cfg, *(cfg.get('sources') or []), *(cfg.get('flow') or [])]
    return sorted((str(p.get('script') or ''), str(p.get('path') or '')) for p in parts if isinstance(p, dict) and p.get('type') == 'python_script')
OWNER_SAVES_CODE = ('it runs a script on this computer, and a script is saved only by the owner, from the editor, where they read it first - '
                    'open it there for them (New, then Routine or Report) instead')


def run_python_script(cfg):
    """{"script": "<Python source>" or "path": "C:/scripts/late_fees.py", "input": "{{s1}}"} - run a Python script on THIS computer
    (standard library only) and read what it prints: JSON rows or CSV for rows, else text. `input` reaches it on stdin; script and
    path take no {{tokens}}. For a RULE that is the same every run and code can compute - a threshold, a match, arithmetic over rows.

    The script does the rule, and an AI step after it reads the output: judgement stays an AI step. `timeout` in seconds (120, at most
    900). A non-zero exit, or running past its time, is the step failing, with the last lines it wrote to stderr as the reason."""
    import subprocess, tempfile
    from pathlib import Path
    src, path = str(cfg.get('script') or ''), str(cfg.get('path') or '').strip()
    if bool(src.strip()) == bool(path): raise RuntimeError('a script step runs `script` (the code, kept here) or `path` (your own .py file) - one of them')
    try: limit = min(SCRIPT_MAX_TIMEOUT, max(1, int(cfg.get('timeout') or SCRIPT_TIMEOUT)))
    except (TypeError, ValueError): limit = SCRIPT_TIMEOUT
    lim, mine = row_limit(cfg)
    with tempfile.TemporaryDirectory(prefix='taskuary-script-') as tmp:
        if path: run_it, name = script_file(path), Path(path).name
        else:
            run_it, name = Path(tmp) / 'script.py', 'the script'
            run_it.write_text(src, encoding='utf-8')
        # -I: no site of the user's, no PYTHON* variable, no script folder on the path - the script and the standard library
        p = spawn.popen([*script_python(), '-I', str(run_it)], cwd=tmp, env=script_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')     # ...in a group of its own (spawn.popen)
        try: out, err = p.communicate(str(cfg.get('input') or ''), timeout=limit)
        except subprocess.TimeoutExpired:
            spawn.end(p); p.kill()
            try: p.communicate(timeout=5)
            except Exception: pass
            raise RuntimeError(f'{name} ran past its {plural(limit, "second")} and was stopped')
    if p.returncode != 0:
        last = ' | '.join((err or out or '').strip().splitlines()[-SCRIPT_ERR_LINES:])[:600]
        raise RuntimeError(f'{name} stopped with exit code {p.returncode}' + (f': {last}' if last else ''))
    rows = script_rows(out or '')
    if rows is not None: return rows_out(rows, lim, unit=f'rows from {name}', mine=mine)
    text = (out or '').strip()
    return f'{plural(len(text.splitlines()), "line")} from {name}', text[:BODY_CHARS]


def run_mcp(cfg):
    """{"tool": "<name>", "tool_args": {...}} - call a tool of the card's MCP server; with no "tool", its tools are listed."""
    from .mcp import run_report
    return run_report(cfg)


def run_database(cfg):
    """{"query"} - ANY database by connection string (postgres/mysql/snowflake/... URLs via
    SQLAlchemy, raw ODBC strings via pyodbc). The string lives on the 'Any database'
    connector card; see db.py."""
    from .db import run_report
    return run_report(cfg)


def run_aws(cfg):
    """{"service": "ec2", "operation": "describe_instances", "params": {}, "path", "region"} - any boto3 call with the AWS card's keys, in `region` (us-east-1) else the card's first."""
    from .aws import run_aws as _run
    return _run(cfg)


def run_s3(cfg):
    """{"bucket", "key" | "prefix"} - read an S3 object, or list under a prefix. See aws.py."""
    from .aws import run_s3_object
    return run_s3_object(cfg)


def run_cwlogs(cfg):
    """{"log_group", "pattern", "hours"} - grep a CloudWatch log group. See aws.py."""
    from .aws import run_cloudwatch_logs
    return run_cloudwatch_logs(cfg)


def run_azure(cfg):
    """{"path": "/subscriptions/<id>/...", "api_version", "method": "GET", "body": {}} - any Azure Resource Manager call: a GET reads; PUT, PATCH, POST or DELETE changes it, on the owner's press."""
    from .azure import run_azure as _run
    return _run(cfg)


def run_azblob(cfg):
    """{"account", "container", "blob" | "prefix"} - read or list Azure blob storage."""
    from .azure import run_azure_blob
    return run_azure_blob(cfg)


def run_azlogs(cfg):
    """{"workspace_id", "query", "hours"} - KQL against a Log Analytics workspace."""
    from .azure import run_azure_logs
    return run_azure_logs(cfg)


def run_entra_users(cfg):
    """{"filter", "select"} - Entra ID people, over Graph on the Azure card's app. See azure.py."""
    from .azure import run_entra_users as _run
    return _run(cfg)


def run_entra_groups(cfg):
    """{"group"} - a group's transitive members, or every group when blank."""
    from .azure import run_entra_groups as _run
    return _run(cfg)


def run_entra_signins(cfg):
    """{"hours", "failed_only"} - Entra sign-in activity (needs P1/P2 + AuditLog.Read.All)."""
    from .azure import run_entra_signins as _run
    return _run(cfg)


def run_entra_licenses(cfg):
    """Licence SKUs with seats consumed vs spare - the unused-seat report."""
    from .azure import run_entra_licenses as _run
    return _run(cfg)


def run_prometheus(cfg):
    """{"query" (PromQL)} - an instant query; each series is a row of its labels + value.
    The base URL (and an optional bearer token) live on the Prometheus card."""
    import requests
    base = (cfg.get('base_url') or '').strip().rstrip('/')
    if not base:
        from . import words
        raise RuntimeError(f"no Prometheus base URL set - {words.card('Prometheus')}")
    hdr = {'Authorization': f"Bearer {cfg['token']}"} if cfg.get('token') else {}
    r = requests.get(f'{base}/api/v1/query', params={'query': cfg['query']}, headers=hdr, timeout=30)
    r.raise_for_status()
    j = r.json()
    if j.get('status') != 'success': raise RuntimeError(f"prometheus: {j.get('error') or j}")
    rows = [{**(s.get('metric') or {}), 'value': (s.get('value') or [None, None])[1]}
            for s in (j.get('data') or {}).get('result') or []]
    lim, mine = row_limit(cfg)
    return rows_out(rows, lim, unit='series', mine=mine)


def run_datadog(cfg):
    """{"name" (optional filter)} - your monitors and their states, the at-a-glance health
    board. Keys live on the Datadog card (api key write-only + application key)."""
    import requests
    site = (cfg.get('site') or 'datadoghq.com').strip()
    params = {'name': cfg['name']} if cfg.get('name') else {}
    r = requests.get(f'https://api.{site}/api/v1/monitor', params=params, timeout=30,
                     headers={'DD-API-KEY': cfg.get('api_key') or '', 'DD-APPLICATION-KEY': cfg.get('app_key') or ''})
    if r.status_code in (401, 403): raise apireads.no(r, f'Datadog said {r.status_code} - check the API key + application key')
    r.raise_for_status()
    rows = [{'name': m.get('name'), 'state': m.get('overall_state'), 'type': m.get('type'),
             'muted': bool((m.get('options') or {}).get('silenced')), 'modified': m.get('modified')}
            for m in r.json()]
    rows.sort(key=lambda m: {'Alert': 0, 'Warn': 1, 'No Data': 2}.get(m['state'], 3))   # trouble first
    lim, mine = row_limit(cfg)
    return rows_out(rows, lim, unit='monitors', mine=mine)


def days_of(cfg, default: int) -> int:
    """A report's `days`, read once: a typo like "week" falls back to the default, and never below 1."""
    try: return max(1, int(cfg.get('days') or default))
    except (TypeError, ValueError): return default


def run_digest(cfg):
    """{"days": 1} - Taskuary's own activity as the data: open work, finished work, pending
    reviews, fresh verdicts, who wrote how often. The Morning digest ships as a report ON
    PURPOSE: the brief lands on the Timeline like any report, its prompt is edited on the
    Reports tab, deleting the source turns it off - and it demonstrates how reports work
    using data every install already has. `store` arrives via resolve_cfg, never persisted."""
    from .digest import gather
    from . import sentjudge
    days = days_of(cfg, 1)
    # the owner's sent words are read before the brief reads its open loops - the Advisor may be switched off (sentjudge)
    try: sentjudge.judge(cfg['store'])
    except Exception as e: logger.warning(f'digest: the sent-words judge was skipped - {e}')
    head = 'yesterday and today so far, distilled' if days == 1 else f'the last {days} days, distilled'
    return head, gather(cfg['store'], days, snapshot=cfg.get('_brief_snapshot'))


def run_evening_inbox(cfg):
    """{"hours": 8} - an executive end-of-day brief over whatever is connected (mail, chat, trackers) and the
    owner's own tasks and agent runs (evening.py): what the owner completed and the three most important open items for tomorrow. Bulk mail,
    system notifications, receipts and suppressed messages are removed before the AI sees rows.
    `store` arrives via resolve_cfg, never persisted."""
    from .evening import brief
    hours = max(1, min(int(cfg.get('hours') or 8), 48))
    # over whatever is connected, not email alone - and a connection that cannot be read goes on `_unread` (render_report)
    return brief(cfg['store'], hours, cfg.get('_unread'), snapshot=cfg.get('_brief_snapshot'))


def run_taskuary(cfg):
    """One Taskuary card as a report SOURCE - a card in the same list as an Intacct query or a
    database, with the same Test button (the owner, 2026-09-20: "it should be in the data sources,
    so you can see what the data looks like, like all other data sources"). Its body is the card's
    sections exactly as the Assistant's payload carries them (assistant.build_sections), plus the
    lines its producers would raise as candidates. `store` arrives via resolve_cfg."""
    from . import assistantblocks as blk
    from . import assistant
    store, c = cfg['store'], blk.card(str(cfg.get('card') or '').strip())
    if not c: raise ValueError(f"no Taskuary card called {cfg.get('card')!r} - choose one of {', '.join(x.id for x in blk.CARDS)}")
    chosen = blk.from_cards(store, [cfg])
    _, parts, _ = assistant.build_sections(store, [], blocks=chosen, report_id=cfg.get('source_id'))
    body = blk.sections_by_card(parts, chosen)[f'{blk.TOKEN_TYPE}.{c.id}']
    raised = []
    for bid in c.blocks:
        b = blk.by_id(bid)
        if b.heading or not chosen[bid].get('on'): continue
        out, _ = blk.render(store, b, blk.stamp(b, chosen[bid], report_id=cfg.get('source_id')))
        raised += [f"[{x.get('key')}] {x.get('facts') or x.get('text') or ''}" for x in (out if isinstance(out, list) else [])]
    if raised: body += '\n\nRAISED BY THIS CARD (posted as candidates, no model needed):\n' + '\n'.join(raised)
    return f"{c.label} - {body.strip().count(chr(10)) + 1} line(s)", body.strip()


def run_assistant(cfg):
    """The 'Assistant' report - the post on the Timeline (assistant.py). Scheduled and worded on the
    Reports tab like the Morning digest, but it does not file prose: run_report_source hands the
    due run to assistant.run, which posts ideas with buttons and state. This executor is what
    PREVIEW shows - the facts a run would hand the model. `store` arrives via resolve_cfg."""
    from .assistant import facts
    from . import assistantblocks as blk
    # systems_only is DERIVED: this report reads no Taskuary block. It used to be "it has sources of
    # its own", which made choosing a source silently give up the inbox (assistantblocks.resolve).
    chosen = blk.resolve(cfg['store'], cfg)
    # `source_id` when the page is previewing a SAVED report: the notes block is per-report
    # (assistant.notes_key), so without it the Preview would show the Assistant's own note
    return 'what the assistant would read right now', facts(
        cfg['store'], cfg.get('watch_source_ids'), cfg.get('watch_sources'),
        systems_only=not blk.reads_taskuary(chosen), blocks=chosen, report_id=cfg.get('source_id'),
        instruction=cfg.get('ai_prompt'))


def run_automate(cfg):
    """{"days": 30} - Taskuary's own traffic as the data: what repeats often enough to
    automate, and the concrete policy/report/switch that would kill it. Ships seeded as
    the weekly 'Automation ideas' report; see toil.py. `store` arrives via resolve_cfg."""
    from .toil import gather
    days = days_of(cfg, 30)
    return f'the last {days} days of repeated toil', gather(cfg['store'], days)


def _planned(name):
    def _fail(cfg): raise NotImplementedError(f"connector type '{name}' is on the roadmap - not implemented yet")
    return _fail


def _newest(path: str, by: str = 'newest'):
    """The file a scheduled report should read. A glob is the point, not a convenience: an export
    that lands as sales-2026-08-25.csv has a different name every morning, so a report naming one
    file exactly is a report that works for a day. The NEWEST match is what "the latest export"
    means. Also accepts a folder, and a plain path unchanged."""
    from glob import glob
    from pathlib import Path
    p = Path(path).expanduser()
    if any(ch in str(p) for ch in '*?['):
        files = [h for h in (Path(x) for x in glob(str(p))) if h.is_file()]
        if not files: raise RuntimeError(f'nothing matches {path} - no file to read')
        # mtime is what "the export that just arrived" means, and it is the right default. But a
        # file NAMED by its date is the case where mtime lies: re-copy last month's archive and it
        # becomes the newest file on disk while sales-2026-08-01.csv is plainly not the latest
        # sales. pick='name' takes the highest-sorting name instead, which for an ISO date IS the
        # latest. The headline always says which file was read, so a wrong guess is visible.
        if str(by or 'newest').lower() == 'name': return sorted(files)[-1]
        return max(files, key=lambda h: h.stat().st_mtime)
    if not p.exists(): raise RuntimeError(f'{p} does not exist on this machine')
    return p


def _rows_from_text(text: str, delim: str = None) -> list:
    """A delimited file as dicts, sniffing the separator when it is not given: exports arrive as
    csv, tsv and semicolon-separated depending on who produced them and in what locale."""
    import csv
    sample = text[:4000]
    if not delim:
        try: delim = csv.Sniffer().sniff(sample, delimiters=',;\t|').delimiter
        except csv.Error: delim = ','
    return [dict(r) for r in csv.DictReader(io.StringIO(text), delimiter=delim)]


def run_local_file(cfg):
    """{"path": "C:/exports/*.csv", "tail": 50, "sheet": "Sheet1"} - a file, folder or glob on
    THIS machine. Taskuary already runs on the owner's own computer, so the spreadsheet somebody
    drops in a folder every morning is a report source like any other - and the alternative was
    a WinRM script or nothing.

    csv/tsv/json/jsonl come back as rows; xlsx too where openpyxl is installed. Anything else is
    read as text and the LAST `tail` lines are shown, because a log's news is at the bottom.
    A folder lists what is in it, newest first, which answers "did today's export arrive?"."""
    import json as _json
    p = _newest(cfg['path'], cfg.get('pick'))
    if is_taskuary_private(p): raise RuntimeError(NOT_A_SOURCE)
    lim, mine = row_limit(cfg)
    if p.is_dir():
        rows = sorted(({'name': f.name, 'bytes': f.stat().st_size,
                        'modified': datetime.fromtimestamp(f.stat().st_mtime).strftime('%Y-%m-%d %H:%M')}
                       for f in p.iterdir() if f.is_file()),
                      key=lambda r: r['modified'], reverse=True)
        return rows_out(rows, lim, unit=f'files in {p.name}', mine=mine)
    suffix = p.suffix.lower()
    if suffix == '.xlsx':
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise RuntimeError('reading .xlsx needs openpyxl - run: pip install openpyxl '
                               '(csv, tsv, json and text need nothing)')
        wb = load_workbook(p, read_only=True, data_only=True)      # data_only: values, not formulae
        ws = wb[cfg['sheet']] if cfg.get('sheet') else wb.active
        it = ws.iter_rows(values_only=True)
        from .sheets import _heads
        first = next(it, []) or []
        head = _heads(['' if h is None else h for h in first], len(first))
        rows = [dict(zip(head, [('' if v is None else v) for v in r])) for r in it]
        wb.close()
        return rows_out(rows, lim, unit=f'rows from {p.name}', mine=mine)
    text = p.read_text(encoding='utf-8', errors='replace')
    if suffix in ('.csv', '.tsv'):
        return rows_out(_rows_from_text(text, '\t' if suffix == '.tsv' else cfg.get('delimiter')),
                        lim, unit=f'rows from {p.name}', mine=mine)
    if suffix == '.jsonl':
        rows = [_json.loads(l) for l in text.splitlines() if l.strip()]
        return rows_out(rows, lim, unit=f'records from {p.name}', mine=mine)
    if suffix == '.json':
        data = _json.loads(text or 'null')
        from .aws import dot_path
        data = dot_path(data, str(cfg.get('path_expr') or ''))
        if isinstance(data, list): return rows_out(data, lim, unit=f'records from {p.name}', mine=mine)
        return f'{p.name}', _json.dumps(data, indent=1, default=str)[:BODY_CHARS]
    lines = text.splitlines()
    try: tail = max(1, int(cfg.get('tail') or 50))
    except (TypeError, ValueError): tail = 50
    shown = lines[-tail:]
    head = f'{p.name} - last {len(shown)} of {len(lines)} lines'
    return head, '\n'.join(shown)[:BODY_CHARS]


def _research(name):
    def run(cfg):
        from . import research
        return getattr(research, f'run_{name}')(cfg)
    from . import research
    run.__doc__ = getattr(research, f'run_{name}').__doc__          # ...its own words, which find_tools hands as its manual (docsync.tool_fields)
    return run


def _calendar(cfg):
    """{"days": 7} - the owner's busy times for the next N days (default 14), every calendar the cards can reach. Read-only."""
    from .calendar import run_calendar
    return run_calendar(cfg)


TRACKERS, TRACKER_VERBS = ('jira', 'monday', 'linear'), ('item', 'projects', 'comment', 'move', 'assign', 'close')     # trackers.NAMES, VERBS
def _lazy_tracker(t):
    def run(cfg):
        from .trackers import run as tracker
        return tracker(t)(cfg)
    from .trackers import run as tracker
    run.__doc__ = tracker(t).__doc__
    return run


def _lazy(module, fn):
    """An executor that lives in its own module, imported on first use - and the composer's
    catalog still sees the real docstring (compose._keys_doc reads it off the wrapper)."""
    import importlib
    def run(cfg): return getattr(importlib.import_module(f'.{module}', __package__), fn)(cfg)
    try: run.__doc__ = getattr(importlib.import_module(f'.{module}', __package__), fn).__doc__
    except Exception: run.__doc__ = f'{module}.{fn}'
    return run


# A WRITE IS CHECKED AGAINST ITS SYSTEM BEFORE ITS CARD IS DRAWN (proposals.queue - one stage for every executor that declares one): type ->
# check(cfg) -> the fields as they will go, each thing it names by NAME with its id (the card says the name, the write runs on the id). It
# raises ValueError where the write cannot happen as asked (a vendor the books do not have): the agent is answered with that, and no card
# stands. A check that cannot reach its system says nothing either way - the card stands as asked. A new write executor adds its own here
CHECKS = {**{t: _lazy('quickbooks', 'check') for t in ('quickbooks_bill', 'quickbooks_expense')}, **{apiwrites.rtype(t): apiwrites.checker(t) for t in apiwrites.types()},
          **{f'{p}_call': agentmarket.check(p) for p in agentmarket.PROVIDERS}}
def checked(store, p: dict) -> dict:
    "`p` (a run_tool proposal) as its system's own check reads it; `p` itself where its type declares none or the system cannot be read now."
    if not (fn := CHECKS.get(str(p.get('type') or ''))): return p
    try: cfg = resolve_cfg(store, p)
    except Exception: return p                 # ...not connected: its card says so, with Connect
    try: return {**p, **fn(cfg)}
    except ValueError: raise
    except Exception as e:
        from loguru import logger
        logger.debug(f"reports: {p.get('type')} was not checked against its system before its card - {e}"); return p


def pair(res) -> tuple:
    """AN EXECUTOR'S ANSWER AS (headline, body), WHICHEVER SHAPE IT GAVE: the pair itself, or the {rows, columns} a connector's own module
    returns. Every reader of an executor reads it here - unpacked as a pair, a dict gave its two KEYS (walk 22, 2026-11-25: an agent's read of
    linkedin_me answered headline "rows", output "columns"; before it, a LinkedIn post's card)."""
    if not isinstance(res, dict): head, body = res; return head, body or ''
    rows = res.get('rows') or []
    return str(res.get('headline') or f"{len(rows)} row{'s' * (len(rows) != 1)}"), json.dumps(rows, default=str)


REGISTRY = {'sqlite': run_sqlite, 'mssql': run_mssql, 'database': run_database,
            # the web as a source: plain REST, a key on a card, nothing new in the exe
            'exa': _research('exa'), 'tavily': _research('tavily'),
            'firecrawl': _research('firecrawl'), 'reader': _research('reader'),
            'brave_search': _research('brave'), 'serpapi': _research('serpapi'),
            'serper': _research('serper'), 'scrapingbee': _research('scrapingbee'),
            'apify': _research('apify'),
            'local_file': run_local_file, 'python_script': run_python_script,
            'aws': run_aws, 's3_object': run_s3, 'cloudwatch_logs': run_cwlogs,
            'azure': run_azure, 'azure_blob': run_azblob, 'azure_logs': run_azlogs,
            'entra_users': run_entra_users, 'entra_groups': run_entra_groups,
            'entra_signins': run_entra_signins, 'entra_licenses': run_entra_licenses,
            'prometheus': run_prometheus, 'datadog': run_datadog,
            'winrm': run_winrm, 'mcp': run_mcp, 'rest': run_rest, 'graphql': run_graphql,
            # Named database cards: the same reader as 'Any database', with the dialect, the
            # default port and the driver name filled in. All reads - see databases.py.
            'postgresql': _lazy('databases', 'runner')('postgresql'),
            'mysql': _lazy('databases', 'runner')('mysql'),
            'clickhouse': _lazy('databases', 'runner')('clickhouse'),
            'snowflake': _lazy('databases', 'runner')('snowflake'),
            'bigquery': _lazy('databases', 'runner')('bigquery'),
            **{e: _lazy('databases', 'runner')(e) for e in ('cockroachdb', 'oracle', 'duckdb')},
            **{e: _lazy('nosql', f'run_{e}') for e in ('mongodb', 'redis', 'neo4j')},       # reads only, each engine its own way (nosql.py)
            # a vendor's REST API read with a key, one row each in apireads.json; and DynamoDB's reads on its own card's keys
            **{f'{t}_read': _lazy('apireads', 'runner')(t) for t in apireads.types()},
            # ...and the same key's writes, only where the row lists them - a write, so an agent's waits for his press (apiwrites.py)
            **{apiwrites.rtype(t): _lazy('apiwrites', 'runner')(t) for t in apiwrites.types()},
            'dynamodb': _lazy('aws', 'run_dynamodb'),
            'obsidian_read': _lazy('obsidian', 'run'),        # an Obsidian vault: a folder of notes on this computer, read where it lies
            # an Agent tools card (treg, Monid): its catalogue searched and inspected (reads), one endpoint called (a write: his card) - agentmarket.py
            **{f'{p}_{v}': getattr(agentmarket, v)(p) for p in agentmarket.PROVIDERS for v in ('search', 'inspect', 'call')},
            # LinkedIn: read who you are, and the one WRITE. Registered like QuickBooks' bill -
            # it exists so it can be PROPOSED on a card narrowed to read; at the default FULL scope it runs.
            'bluesky_me': _lazy('social', 'run_bluesky_me'),
            'bluesky_timeline': _lazy('social', 'run_bluesky_timeline'),
            'bluesky_post': _lazy('social', 'run_bluesky_post'),
            'mastodon_me': _lazy('social', 'run_mastodon_me'),
            'mastodon_timeline': _lazy('social', 'run_mastodon_timeline'),
            'mastodon_post': _lazy('social', 'run_mastodon_post'),
            # ...and the two whose cards read an inbox (inboxes.py): a post on the same sign-in
            'reddit_post': _lazy('inboxes', 'run_reddit_post'), 'x_post': _lazy('inboxes', 'run_x_post'),
            'linkedin_me': _lazy('linkedin', 'run_linkedin_me'),
            'linkedin_post': _lazy('linkedin', 'run_linkedin_post'),
            'github_issue': _lazy('github', 'run_github_issue'),     # a new issue, on the owner's press (github.run_github_issue)
            'github_issues': _lazy('github', 'run_github_issues'), 'github_close': _lazy('github', 'run_github_close'),
            'github_repos': _lazy('github', 'run_github_repos'),     # ...the repositories its token reaches
            'github_branches': _lazy('github', 'run_github_branches'),     # ...and the branches on one
            # Robinhood over its hosted MCP: the manifest, the reads, and the one write.
            # The write is registered like QuickBooks' bill - PROPOSED on a card narrowed to read, run at FULL.
            'robinhood_tools': _lazy('robinhood', 'run_robinhood_tools'),
            'robinhood_read': _lazy('robinhood', 'run_robinhood_read'),
            'robinhood_order': _lazy('robinhood', 'run_robinhood_order'),
            'intacct': run_intacct, 'intacct_fields': run_intacct_fields,
            # ...and the two WRITES: generic by object, like the reads. Gated by the card's scope
            # - narrowed to read, an agent proposes them and the owner approves; at the default FULL scope they run.
            'intacct_create': run_intacct_create, 'intacct_update': run_intacct_update,
            # QuickBooks Online: three reads, and the first two WRITES a Corporate system has here -
            # a bill and a paid expense, gated by the card's scope (proposals below write)
            'quickbooks': _lazy('quickbooks', 'run_quickbooks'), 'quickbooks_vendors': _lazy('quickbooks', 'run_quickbooks_vendors'),
            'quickbooks_accounts': _lazy('quickbooks', 'run_quickbooks_accounts'),
            'quickbooks_bill': _lazy('quickbooks', 'run_quickbooks_bill'), 'quickbooks_expense': _lazy('quickbooks', 'run_quickbooks_expense'),
            # Amazon SP-API (amazon_sp.py): a seller's reports, requested, waited for and parsed to rows. READ-ONLY - the
            # only POST it makes is createReport, which asks Amazon to build a report to read
            'amazon_report': _lazy('amazon_sp', 'run_amazon_report'),
            'amazon_sales_traffic': _lazy('amazon_sp', 'run_amazon_sales_traffic'),
            'amazon_orders': _lazy('amazon_sp', 'run_amazon_orders'),
            'amazon_inventory': _lazy('amazon_sp', 'run_amazon_inventory'),
            'amazon_settlement': _lazy('amazon_sp', 'run_amazon_settlement'),
            'amazon_marketplaces': _lazy('amazon_sp', 'run_amazon_marketplaces'),
            # Amazon Business (same card, same LWA login): purchases as reconciliation sees them, with their invoice numbers
            'amazon_business_transactions': _lazy('amazon_sp', 'run_amazon_business_transactions'),
            # ...and one invoice or credit memo as its PDF, fetched to a local folder like sftp_get - for an agent's lookup
            'amazon_invoice_pdf': _lazy('amazon_sp', 'run_amazon_invoice_pdf'),
            # Stripe (stripe.py): payments, payouts, disputes, subscriptions. READ-ONLY - GETs to api.stripe.com and nothing else
            **{t: _lazy('stripe', f'run_{t}') for t in STRIPE_TYPES},
            # A stateful report: the scheduler opens a batch, the page confirms amounts, and Review sends. An agent's call and a card's
            # press open that same batch (invoice_workflow.open_batch) and answer what is in it - never a sentence about a preview
            'zoho_monthly_invoices': _lazy('invoice_workflow', 'run'),
            'zoho_invoices': _lazy('zoho', 'run_invoices'), 'zoho_customers': _lazy('zoho', 'run_customers'),     # ...and what its sign-in reads
            # the bank and card feed (teller.py): where a transaction comes from before it becomes a bill
            'teller_accounts': _lazy('teller', 'run_teller_accounts'), 'teller_transactions': _lazy('teller', 'run_teller_transactions'),
            'teller_balances': _lazy('teller', 'run_teller_balances'),
            'teller_spend': _lazy('teller', 'run_teller_spend'),      # the rollup: how much, per card and in total
            # the same feed for everyone else (simplefin.py): Teller stopped taking signups, so this
            # is the one an owner can actually connect - same four tools, one cached call behind them
            'simplefin_accounts': _lazy('simplefin', 'run_simplefin_accounts'),
            'simplefin_transactions': _lazy('simplefin', 'run_simplefin_transactions'),
            'simplefin_balances': _lazy('simplefin', 'run_simplefin_balances'),
            'simplefin_spend': _lazy('simplefin', 'run_simplefin_spend'),
            # market data (markets.py): the watchlist, the filing and the FX rate as report sources.
            # These five cards need no credentials at all, which is why they are the ones CI exercises.
            'coingecko_prices': _lazy('markets', 'run_coingecko_prices'), 'fx_rates': _lazy('markets', 'run_fx_rates'),
            'alchemy_prices': _lazy('alchemy', 'run_alchemy_prices'),
            'alchemy_wallet': _lazy('alchemy', 'run_alchemy_wallet'),
            'yahoo_quotes': _lazy('markets', 'run_yahoo_quotes'), 'yahoo_history': _lazy('markets', 'run_yahoo_history'),
            'edgar_filings': _lazy('markets', 'run_edgar_filings'), 'edgar_facts': _lazy('markets', 'run_edgar_facts'),
            'fred_series': _lazy('markets', 'run_fred_series'),
            # twelvedata and alphavantage: quotes and (twelvedata only) technical indicators, keyed
            'td_quotes': _lazy('markets', 'run_td_quotes'), 'td_indicator': _lazy('markets', 'run_td_indicator'),
            'av_quotes': _lazy('markets', 'run_av_quotes'),
            # five more providers (2026-09-08), no signup available for any of them - every field
            # mapping is written from documentation, not a live response (see markets.py docstring)
            'finnhub_quotes': _lazy('markets', 'run_finnhub_quotes'), 'finnhub_news': _lazy('markets', 'run_finnhub_news'),
            'finnhub_earnings': _lazy('markets', 'run_finnhub_earnings'), 'finnhub_insiders': _lazy('markets', 'run_finnhub_insiders'),
            'polygon_bars': _lazy('markets', 'run_polygon_bars'), 'polygon_snapshot': _lazy('markets', 'run_polygon_snapshot'),
            'tiingo_history': _lazy('markets', 'run_tiingo_history'), 'tiingo_news': _lazy('markets', 'run_tiingo_news'),
            'marketstack_eod': _lazy('markets', 'run_marketstack_eod'), 'eodhd_eod': _lazy('markets', 'run_eodhd_eod'),
            'fmp_fundamentals': _lazy('markets', 'run_fmp_fundamentals'), 'fmp_ratios': _lazy('markets', 'run_fmp_ratios'),
            'alpaca_quotes': _lazy('markets', 'run_alpaca_quotes'), 'alpaca_bars': _lazy('markets', 'run_alpaca_bars'),
            # the strategy screen: conditions in config, only the matches out (markets.py)
            'markets_screen': _lazy('markets', 'run_markets_screen'),
            # the semantic layer over the ERP: a number that was PROVED, and the check that keeps it proved
            'metric': run_metric, 'metric_check': run_metric_check, 'connection': _lazy('channels', 'run_connection'),
            'rss': run_rss, 'digest': run_digest, 'evening_inbox': run_evening_inbox,
            'automate': run_automate, 'assistant': run_assistant, 'taskuary': run_taskuary,
            # a dashboard's own reads: Taskuary's tables as rows, and the dashboard itself (its sources, run and kept - dashboards.py)
            'taskuary_data': _lazy('dashboards', 'run_taskuary_data'), 'dashboard': lambda cfg: _dashboard_preview(cfg),
            'calendar': _calendar,       # the owner's busy times, off the Outlook (and Google) cards - read-only
            'agent': run_agent,          # the AI itself: a saved skill or a prompt, run by a CLI agent on the schedule
            # files & sheets people already keep: a Google Sheet, a SharePoint list, a file in a library
            'google_sheets': _lazy('sheets', 'run_google_sheets'),
            'sharepoint_list': _lazy('sharepoint', 'run_sharepoint_list'), 'sharepoint_file': _lazy('sharepoint', 'run_sharepoint_file'),
            # ...and an agent's file saved into a library or onto the owner's OneDrive: a write, so an agent's waits for his press (scopes.reaches)
            'sharepoint_save': _lazy('sharepoint', 'run_sharepoint_save'), 'onedrive_save': _lazy('sharing', 'run_onedrive_save'),
            # the knowledge base: documents indexed in this store (knowledge.py) - searched, and refreshed on a schedule
            'kb_search': _lazy('knowledge', 'run_kb_search'), 'kb_reindex': _lazy('knowledge', 'run_kb_reindex'), 'kb_add': _lazy('knowledge', 'run_kb_add'),
            'image_generate': _lazy('images', 'run_image_tool'),   # a picture, filed on its task or message
            'kling_video': _lazy('videotools', 'run_kling_video'), 'runway_video': _lazy('videotools', 'run_runway_video'),   # a clip, into the task's outputs
            'handbook_search': _lazy('handbook', 'run_handbook_search'), 'handbook_write': _lazy('handbook', 'run_handbook_write'),
            'handbook_vote': _lazy('handbook', 'run_handbook_vote'),
            'hub_search': _lazy('hub', 'run_hub_search'), 'hub_write': _lazy('hub', 'run_hub_write'),
            'hub_vote': _lazy('hub', 'run_hub_vote'), 'hub_comment': _lazy('hub', 'run_hub_comment'),
            'hub_page': _lazy('hub', 'run_hub_page'), 'hub_verify': _lazy('hub', 'run_hub_verify'),
            # the trackers (trackers.py): an item read, and the write-back - comment, move, assign, close - each reaching people, so an agent's
            # waits for a press
            **{f'{t}_{v}': _lazy_tracker(f'{t}_{v}') for t in TRACKERS for v in TRACKER_VERBS},
            # files in and files out (files.py): the network share and the SFTP server. The first
            # connectors here that can PUT a file somewhere - reads reuse run_local_file's parsers,
            # writes are proposal-gated below scope 'write' like a bill.
            'smb_read': _lazy('files', 'run_smb_read'), 'smb_write': _lazy('files', 'run_smb_write'),
            'smb_move': _lazy('files', 'run_smb_move'),
            'sftp_list': _lazy('files', 'run_sftp_list'), 'sftp_get': _lazy('files', 'run_sftp_get'),
            'sftp_put': _lazy('files', 'run_sftp_put'), 'sftp_move': _lazy('files', 'run_sftp_move'),
            **{n: _planned(n) for n in PLANNED}}


def _dashboard_preview(cfg):
    """A dashboard read as a report reads it: its headline, and every panel as the page draws it - the words its own run files."""
    from . import dashboards
    return dashboards.as_text(cfg, dashboards.collect(cfg['store'], cfg))


def executor_for(type_name):
    """Return a report executor with an actionable error for a stale running process.

    During a source-checkout upgrade, a newly seeded report can briefly exist in SQLite before
    the already-running server has reloaded the matching registry entry. A bare ``KeyError``
    makes that harmless version skew look like a malformed AI-created report.
    """
    name = str(type_name or 'rest').strip() or 'rest'
    executor = REGISTRY.get(name)
    if executor is None:
        raise RuntimeError(
            f"Report type {name!r} is not available in this running Taskuary. "
            "Restart Taskuary to load the latest code, then run the report again."
        )
    return executor

# WHICH CONNECTOR CARD OWNS EACH EXECUTOR TYPE - roles and creds resolve there. One rule: the card its name is (`postgresql`), else the card
# its name begins with (`robinhood_read` on robinhood, `jira_item` on jira: robinhood's three were named for no card, and its agent's read
# looked for a card of type robinhood_read). Only the ones named apart from their card are listed: the s3/cloudwatch types run on the aws
# card's keys, the blob/logs and Entra types on the azure card's app.
CARD_OF = {'s3_object': 'aws', 'cloudwatch_logs': 'aws', **{t: 'azure' for t in ('entra_users', 'entra_groups', 'entra_signins', 'entra_licenses')},
           'calendar': 'outlook', 'onedrive_save': 'outlook', **{t: 'smb_file' for t in ('smb_read', 'smb_write', 'smb_move')},
           **{t: 'zoho_invoice' for t in ('zoho_monthly_invoices', 'zoho_invoices', 'zoho_customers')},
           **{t: 'amazon_sp' for t in ('amazon_report', 'amazon_sales_traffic', 'amazon_orders', 'amazon_inventory', 'amazon_settlement', 'amazon_marketplaces', 'amazon_business_transactions', 'amazon_invoice_pdf')},
           'fx_rates': 'frankfurter', 'edgar_filings': 'sec_edgar', 'edgar_facts': 'sec_edgar', 'td_quotes': 'twelvedata', 'td_indicator': 'twelvedata',
           'av_quotes': 'alphavantage', 'markets_screen': 'screen', 'kb_search': 'knowledge', 'kb_reindex': 'knowledge', 'kb_add': 'knowledge',
           'runway_video': 'runway_image',     # Runway's video spends the same key as its pictures
           **{t: 'handbook' for t in ('hub_search', 'hub_write', 'hub_vote', 'hub_comment', 'hub_page', 'hub_verify')}}

@functools.cache
def _card_types() -> frozenset:
    from .store import DEFAULT_ROLES
    from .connectorcatalog import cards
    return frozenset(DEFAULT_ROLES) | {c['type'] for c in cards()}

@functools.cache
def card_of(t):
    if not t or t in CARD_OF: return CARD_OF.get(t, t)
    if t in (types := _card_types()): return t
    return max((t[:i] for i, ch in enumerate(t) if ch == '_' and t[:i] in types), key=len, default=t)


def _connector(store, typ, connector_id=None, with_secret=False):
    """Resolve an explicitly selected instance, or the active/default instance for legacy
    report configs. Refuse an id belonging to another connector type."""
    c = store.get_connector(int(connector_id), with_secret=with_secret) if connector_id else \
        store.get_connector_by_type(typ, with_secret=with_secret)
    return c if c and runs_on(c, typ) else None


def runs_on(c: dict, typ: str) -> bool:
    "Is `c` a card executor type `typ` runs on: its own, or - for an MCP call - a vendor's MCP server Taskuary holds the sign-in to (remotemcp)."
    from .remotemcp import MCPS
    return typ == 'connection' or (c or {}).get('Type') == typ or typ == 'mcp' and (c or {}).get('Type') in MCPS


def mcp_connection(store, connector_id=None) -> dict:
    "An MCP call on a vendor's card: its server, reached with Taskuary's own sign-in (remotemcp.connection) - nothing for any other card."
    from . import remotemcp
    return remotemcp.connection(store, connector_id) if connector_id else {}


def tool_choices(store, t: str, tid=None) -> list:
    """The cards an agent's call to tool `t` may run on: on, a tool, and its task's to use (workstreams.may_use) - its own profile's first (the
    owner, 2026-12-28: "first use the one from same profile of course"), then the untagged ones."""
    from .store import roles_of
    from .workstreams import may_use, own_first
    live = [c for c in store.connectors_by_type(card_of(t)) if c.get('Active') and 'tool' in roles_of(c)]
    if len(live) < 2 or not tid: return live
    return own_first(store, tid, [c for c in live if may_use(store, tid, c['ConnectorId'])]) or live


def tool_card(store, t: str, connector_id=None, tid=None):
    """THE card an agent's call to tool `t` runs on: the one it names (None when that number is no card), else the one of its type that
    is on and a tool - never the first row, which read one company's books as another's, or refused "not an agent tool" beside the
    card that is one. With none such, the first of the type, for the refusal that says why; ValueError naming them when several are.
    `tid`: the task whose agent calls - of several, the ones its task may use (workstreams.may_use): a card for each profile is no choice."""
    from .workstreams import of_task, tagger
    if connector_id not in (None, ''): return store.get_connector(int(connector_id))
    rows, live = store.connectors_by_type(card_of(t)), tool_choices(store, t, tid)
    if len(live) > 1 and tid and (mine := of_task(store, int(tid))):
        tag = tagger(store); live = [c for c in live if tag(c['ConnectorId']) == mine] or live
    if len(live) > 1:
        # ...its way on names the field it lacked: the example call it was answered with lacked it too, so a copy of it was refused again
        from .agenttools import refusal
        from .docsync import choices
        raise ValueError(refusal(f'{len(live)} {card_of(t)} connections are agent tools, and the call named none',
                                 f'make the same call with connector_id: {choices(live)}'))
    return live[0] if live else (rows[0] if rows else None)


def mssql_connection(store, connector_id=None) -> dict:
    """The SQL Server CONNECTION lives on the mssql connector card (set up once, tested
    there); report configs carry only query/ai_prompt/schedule and inherit it here.
    Per-report overrides still win if present."""
    c = _connector(store, 'mssql', connector_id, with_secret=True)
    if not c: return {}
    cfg = json.loads(c.get('ConfigJson') or '{}')
    if c.get('Secret'): cfg.setdefault('password', c['Secret'])
    return {k: v for k, v in cfg.items() if v}


def winrm_connection(store, connector_id=None) -> dict:
    """Same connection-card pattern as mssql: the host lives on the winrm connector."""
    c = _connector(store, 'winrm', connector_id)
    cfg = json.loads((c or {}).get('ConfigJson') or '{}')
    return {k: v for k, v in cfg.items() if v}


def _card(store, typ, secret_as, connector_id=None):
    c = _connector(store, typ, connector_id, with_secret=True)
    if not c: return {}
    cfg = json.loads(c.get('ConfigJson') or '{}')
    if c.get('Secret'): cfg.setdefault(secret_as, c['Secret'])
    return {k: v for k, v in cfg.items() if v}


def database_connection(store, connector_id=None) -> dict:
    """The connection string lives on the 'Any database' card; its write-only secret fills
    the string's {password} placeholder."""
    return _card(store, 'database', 'password', connector_id)


def aws_connection(store, connector_id=None) -> dict:
    return _card(store, 'aws', 'secret_access_key', connector_id)


def azure_connection(store, connector_id=None) -> dict:
    """The Azure card's own app, else the Outlook connector's saved Graph app - one app
    registration can hold Graph permissions AND Azure RBAC roles, so the borrow is real."""
    cfg = _card(store, 'azure', 'client_secret', connector_id)
    if not (cfg.get('client_id') and cfg.get('client_secret')):
        cfg = {**_card(store, 'outlook', 'client_secret'), **cfg}
    return cfg


def intacct_connection(store, connector_id=None) -> dict:
    """Five credentials, two of them passwords: the API user's (the card's Secret) and the sender's
    (sealed in the config, write-only - the card declares it, connectorcatalog.json). The ids stay
    readable on the card, so a typo in the sender id can still be seen."""
    return _card(store, 'intacct', 'user_password', connector_id)


def _simplefin_connection(store, connector_id=None) -> dict:
    from .simplefin import connection
    return connection(store, connector_id)


def _teller_connection(store, connector_id=None) -> dict:
    from .teller import connection
    return connection(store, connector_id)


def _quickbooks_connection(store, connector_id=None) -> dict:
    from .quickbooks import connection
    return connection(store, connector_id)


def _amazon_connection(store, connector_id=None) -> dict:
    from .amazon_sp import connection
    return connection(store, connector_id)


def _stripe_connection(store, connector_id=None) -> dict:
    from .stripe import connection
    return connection(store, connector_id)


def prometheus_connection(store, connector_id=None) -> dict:
    """base_url (+ optional bearer token as the write-only secret) lives on the card."""
    return _card(store, 'prometheus', 'token', connector_id)


def datadog_connection(store, connector_id=None) -> dict:
    """site + application key on the card; the API key is the write-only secret."""
    return _card(store, 'datadog', 'api_key', connector_id)


def _sharepoint_connection(store, connector_id=None) -> dict:
    from .sharepoint import sharepoint_connection
    return sharepoint_connection(store, connector_id)


def _tracker_connection(t):
    def conn(store, connector_id=None) -> dict:
        from .trackers import connection
        return connection(t)(store, connector_id)
    return conn


def _sheets_connection(store, connector_id=None) -> dict:
    from .sheets import google_sheets_connection
    return google_sheets_connection(store, connector_id)


def _apikey_card(typ):
    """A card whose whole configuration is one key: the secret arrives as `api_key`."""
    return lambda store, connector_id=None: _card(store, typ, 'api_key', connector_id)


def _read_card(t):
    """A vendor read's card (apireads.json): its key as `api_key`, with the store - a Google Analytics or Power BI read spends the app's own
    sign-in beside its card's key - and the card a sign-in by OAuth renews its tokens through (apireads._token)."""
    return lambda store, connector_id=None: {**_card(store, t, 'api_key', connector_id), 'store': store, 'connector_id': connector_id}


def _inbox_card(t):
    "An inbox card's write (reddit_post, x_post): the card, secret and all, as `_card` - inboxes signs in from it as it does to read."
    def conn(store, connector_id=None) -> dict:
        c = _connector(store, t, connector_id, with_secret=True)
        return {'_card': c, 'token': c.get('Secret')} if c else {}
    return conn


def linkedin_connection(store, connector_id=None) -> dict:
    """The access token IS the card's secret, and it arrives as `token` because that is the name
    linkedin._headers reads. Without this the card holds a token nobody can spend: resolve_cfg
    hands the config back untouched and every call answers "LinkedIn needs an access token" with
    the token sitting right there on the card (2026-09-22)."""
    return _card(store, 'linkedin', 'token', connector_id)


def github_connection(store, connector_id=None) -> dict:
    "The GitHub card's token, as `token` - only that: its repos and routes are the poller's, never an issue's say."
    c = _connector(store, 'github', connector_id, with_secret=True)
    return {'token': c['Secret']} if c and c.get('Secret') else {}


def bluesky_connection(store, connector_id=None) -> dict:
    """The app password is the secret, and it arrives as `app_password` because that is what
    social.session reads. `_cid` rides along so the session cache is per CARD - two Bluesky
    accounts on one install must not share one login."""
    from .reports import _connector as _c       # noqa: F401 - same module, named for the reader
    cfg = _card(store, 'bluesky', 'app_password', connector_id)
    c = _connector(store, 'bluesky', connector_id)
    return {**cfg, '_cid': (c or {}).get('ConnectorId')}


def mastodon_connection(store, connector_id=None) -> dict:
    return _card(store, 'mastodon', 'token', connector_id)


def market_connection(store, connector_id=None, card='treg') -> dict:
    "An Agent tools card's key as `token`, with the store its price on record is written to (agentmarket._note)."
    return {**_card(store, card, 'token', connector_id), 'store': store}


def engine_connection(engine):
    """One resolver per named database card. Its write-only secret is the PASSWORD, exactly as on
    the 'Any database' card - databases.url_for builds the URL around it."""
    return lambda store, connector_id=None: _card(store, engine, 'password', connector_id)


def robinhood_connection(store, connector_id=None) -> dict:
    """The MCP url (optional - it defaults) plus the bearer token, which IS the card's one
    write-only Secret. `url` and `token` are both CONNECTION_KEYS, so a tool call cannot point
    the token somewhere else."""
    return _card(store, 'robinhood', 'token', connector_id)


def smb_connection(store, connector_id=None) -> dict:
    """The share root and its OPTIONAL credentials (blank = the owner's own Windows session), plus
    the store itself - because `smb_write` takes an attachment id and an attachment is a row in it."""
    return {**_card(store, 'smb_file', 'password', connector_id), 'store': store}


def sftp_connection(store, connector_id=None) -> dict:
    """host/port/username/root/hostkey on the card; the one secret is a password OR a private key
    (files._client tells them apart by its BEGIN line, so one field covers both). The store rides
    along for the same reason it does above."""
    return {**_card(store, 'sftp', 'password', connector_id), 'store': store}


def _screen_connection(store, connector_id=None) -> dict:
    from .markets import screen_connection
    return screen_connection(store, connector_id)


def alpaca_connection(store, connector_id=None) -> dict:
    """Two credentials, not one: key_id is an ordinary ConfigJson field (it identifies, it does
    not authorise alone) and secret_key is the card's one write-only Secret - the same _card
    shape aws_connection uses, not _apikey_card's single key."""
    return _card(store, 'alpaca', 'secret_key', connector_id)


def _zoho_connection(store, connector_id=None) -> dict:
    from .zoho import connection
    return connection(store, connector_id)


CONNECTION_OF = {**{t: _zoho_connection for t in ('zoho_monthly_invoices', 'zoho_invoices', 'zoho_customers')}, 'mssql': mssql_connection, 'winrm': winrm_connection, 'database': database_connection, 'mcp': mcp_connection,
                 'exa': _apikey_card('exa'), 'tavily': _apikey_card('tavily'),
                 'firecrawl': _apikey_card('firecrawl'), 'reader': lambda store, connector_id=None: {**_card(store, 'reader', 'api_key', connector_id), 'store': store},
                 'brave_search': _apikey_card('brave_search'), 'serpapi': _apikey_card('serpapi'),
                 'serper': _apikey_card('serper'), 'scrapingbee': _apikey_card('scrapingbee'),
                 'apify': _apikey_card('apify'),
                 'kling_video': _apikey_card('kling'), 'runway_video': _apikey_card('runway_image'),
                 # fred needs no entry here - fredgraph.csv is keyless, unlike its JSON api
                 'td_quotes': _apikey_card('twelvedata'), 'td_indicator': _apikey_card('twelvedata'),
                 'av_quotes': _apikey_card('alphavantage'),
                 'alchemy_prices': _apikey_card('alchemy'), 'alchemy_wallet': _apikey_card('alchemy'),
                 'finnhub_quotes': _apikey_card('finnhub'), 'finnhub_news': _apikey_card('finnhub'),
                 'finnhub_earnings': _apikey_card('finnhub'), 'finnhub_insiders': _apikey_card('finnhub'),
                 'polygon_bars': _apikey_card('polygon'), 'polygon_snapshot': _apikey_card('polygon'),
                 'tiingo_history': _apikey_card('tiingo'), 'tiingo_news': _apikey_card('tiingo'),
                 'marketstack_eod': _apikey_card('marketstack'), 'eodhd_eod': _apikey_card('eodhd'),
                 'fmp_fundamentals': _apikey_card('fmp'), 'fmp_ratios': _apikey_card('fmp'),
                 'alpaca_quotes': alpaca_connection, 'alpaca_bars': alpaca_connection,
                 # the write shares the card, so an approved proposal reaches the same account
                 'robinhood_tools': robinhood_connection, 'robinhood_read': robinhood_connection,
                 'robinhood_order': robinhood_connection,
                 'linkedin_me': linkedin_connection, 'linkedin_post': linkedin_connection,
                 'github_issue': github_connection, 'github_issues': github_connection, 'github_close': github_connection,
                 'github_repos': github_connection, 'github_branches': github_connection,
                 'bluesky_me': bluesky_connection, 'bluesky_timeline': bluesky_connection,
                 'bluesky_post': bluesky_connection,
                 'mastodon_me': mastodon_connection, 'mastodon_timeline': mastodon_connection,
                 'mastodon_post': mastodon_connection,
                 'reddit_post': _inbox_card('reddit'), 'x_post': _inbox_card('x'),
                 **{f'{p}_{v}': (lambda p: lambda store, connector_id=None: market_connection(store, connector_id, p))(p)
                    for p in agentmarket.PROVIDERS for v in ('search', 'inspect', 'call')},
                 **{e: engine_connection(e) for e in
                    ('postgresql', 'mysql', 'clickhouse', 'snowflake', 'bigquery', 'cockroachdb', 'oracle', 'duckdb', 'mongodb', 'redis', 'neo4j')},
                 'aws': aws_connection, 's3_object': aws_connection, 'cloudwatch_logs': aws_connection,
                 'dynamodb': lambda store, connector_id=None: _card(store, 'dynamodb', 'secret_access_key', connector_id),
                 'obsidian_read': lambda store, connector_id=None: _card(store, 'obsidian', 'api_key', connector_id),     # its vault folder
                 **{f'{t}_read': _read_card(t) for t in apireads.types()
                    if t not in apireads.BORROWED},
                 **{apiwrites.rtype(t): _read_card(t) for t in apiwrites.types()},
                 'azure': azure_connection, 'azure_blob': azure_connection, 'azure_logs': azure_connection,
                 'entra_users': azure_connection, 'entra_groups': azure_connection,
                 'entra_signins': azure_connection, 'entra_licenses': azure_connection,
                 'prometheus': prometheus_connection, 'datadog': datadog_connection,
                 'intacct': intacct_connection, 'intacct_fields': intacct_connection,
                 'intacct_create': intacct_connection, 'intacct_update': intacct_connection,
                 **{t: _quickbooks_connection for t in ('quickbooks', 'quickbooks_vendors', 'quickbooks_accounts', 'quickbooks_bill', 'quickbooks_expense')},
                 **{t: _stripe_connection for t in STRIPE_TYPES},
                 **{t: _amazon_connection for t in ('amazon_report', 'amazon_sales_traffic', 'amazon_orders', 'amazon_inventory', 'amazon_settlement', 'amazon_marketplaces', 'amazon_business_transactions', 'amazon_invoice_pdf')},
                 **{t: _teller_connection for t in ('teller_accounts', 'teller_transactions', 'teller_balances', 'teller_spend')},
                 **{t: _simplefin_connection for t in ('simplefin_accounts', 'simplefin_transactions',
                                                       'simplefin_balances', 'simplefin_spend')},
                 # both borrow: SharePoint the Outlook tenant app, Sheets the Gmail card's Google client
                 'sharepoint_list': _sharepoint_connection, 'sharepoint_file': _sharepoint_connection, 'sharepoint_save': _sharepoint_connection,
                 'google_sheets': _sheets_connection,
                 **{t: smb_connection for t in ('smb_read', 'smb_write', 'smb_move')},
                 **{t: sftp_connection for t in ('sftp_list', 'sftp_get', 'sftp_put', 'sftp_move')},
                 'markets_screen': _screen_connection,
                 **{f'{t}_{v}': _tracker_connection(t) for t in TRACKERS for v in TRACKER_VERBS}}


# Report types whose data IS the store - they reach no further than the local database, so they
# can neither be slow nor unreachable. Everything else dials out: a SQL box, an API, a share.
# run_due_reports runs these FIRST for that reason, so keep the two uses of this list together.
# What any call reads with no card: Taskuary's own certified figures (semantic.py), facts every agent is told to fetch with run_system
OWN_RECORDS = ('metric', 'metric_check')
STORE_BACKED = ('connection', 'onedrive_save', 'taskuary', 'taskuary_data', 'dashboard', 'digest', 'evening_inbox', 'automate', 'assistant', 'agent', 'calendar', 'kb_search', 'kb_reindex', 'kb_add',
                'metric', 'metric_check', 'handbook_search', 'handbook_write', 'handbook_vote',
                'hub_search', 'hub_write', 'hub_vote', 'hub_comment', 'hub_page', 'hub_verify', 'image_generate',
                # Google Drive and OneDrive read with the app's own sign-ins, which the store holds (apireads._token)
                'google_drive_read', 'onedrive_read', 'office365_files_read')


def gate(store, cfg: dict, *, routine_step=False) -> None:
    """Refuse to run a source whose connection is switched off, or whose scope does not allow this
    action - on a schedule exactly as in a preview (the owner, 2026-09-27: a switched-off card kept
    writing on its schedule). The error is the run's failure, in words that say what to do."""
    t = cfg.get('type')
    # A REPORT READS (2026-10-25): a comment or a move on a tracker reaches people, and a schedule is nobody's press
    from .trackers import TYPES
    if t in TYPES: raise RuntimeError(f'{t} writes to a tracker - it runs only as a proposal you approve on a task, never as a report source')
    if t in map(apiwrites.rtype, apiwrites.types()):
        if not routine_step: raise RuntimeError(f'{t} writes to {card_of(t)} - it runs only on your press on a task, never as a report source')
        if not cfg.get('connector_id') or not _connector(store, card_of(t), cfg['connector_id']):
            raise RuntimeError('Select the connection for this routine step before running it.')
    if t in STORE_BACKED or not (c := _connector(store, card_of(t), cfg.get('connector_id'))): return
    if not c.get('Active'): raise RuntimeError(f'the {card_of(t)} connection is off - turn it on under Connections')
    from . import scopes
    scopes.require(c, t)


def resolve_cfg(store, cfg: dict) -> dict:
    cfg = {k: v for k, v in cfg.items() if k not in ('checked', '_removes')}      # ...what a card showed is its press's alone to say (proposals._run)
    if cfg.get('type') in STORE_BACKED:
        return {**cfg, 'store': store}   # their data IS the store (the agent's: its profile; the calendar's: the cards; the knowledge base: its index)
    conn = CONNECTION_OF.get(cfg.get('type'))
    if conn:
        saved = conn(store, cfg.get('connector_id')) if cfg.get('connector_id') else conn(store)
        # A HighLevel token belongs to one sub-account. Select another card to change locations.
        if cfg.get('type') in ('gohighlevel_read', 'gohighlevel_write') and saved.get('api_key'):
            cfg = {k: v for k, v in cfg.items() if k not in ('location_id', 'api_key')}
        return {**saved, **{k: v for k, v in cfg.items() if v not in (None, '')}}
    return cfg


AI_SYSTEM = shipped.prompt('reports-summary')

# The rows come back as a spreadsheet, and as a chart only when the answer asks for one (artifacts.chart_asked): the model that
# just read every row knows whether a picture answers the instruction, and which column is the measure.
CHART_SYSTEM = shipped.prompt('reports-chart')


def source_label(sub: dict, i: int) -> str:
    return (sub.get('label') or '').strip() or f"{sub.get('type', 'rest')} #{i}"


# ── WHOSE SYSTEM A SOURCE READS (the owner, 2026-11-03) ─────────────────────────────────────────────────────────────────────────────
# A report built only from the owner's own systems - their database, their books - is trusted; one that read anything from outside is
# a stranger's (origin.report_rests_on). Each source carries `own_system`, the switch on its card; unset, the catalogue's group decides
# (connectorcatalog.json `own_systems`). Taskuary's other store readers are never one (a card, the digest, an agent: what they read is open).
# HIS OWN DATA IS HIS (2026-11-17): a report or dashboard on Taskuary's own data ran as a stranger's task once sent to an agent - no tools, a
# cut copy, the work handed back with no Trust in sight. The instruction is his typed line and the report is data he set up; an outsider's
# words inside its rows stay fenced as data by the source fence, as for any own-system read of mail.
OWN_DATA = ('taskuary_data', 'dashboard', 'evening_inbox')
# ...and OF THOSE, THE ONES THAT RETELL HIS OWN MAIL AND TASKS (the owner's 10-day Advisor read, 2026-11-29: the digest, the end-of-day checkup and
# the at-a-glance dashboard were read as "parts of his work" - the Advisor pitched fixes to Taskuary and trusted a digest's "still open" over the
# task the owner had closed). A second-hand copy of facts read first-hand elsewhere; a report on one of his systems is first-hand
RETELLS_THE_HUB = ('digest', 'evening_inbox', 'taskuary', 'taskuary_data', 'dashboard')

def own_default(t) -> bool:
    from .connectorcatalog import by_type, own_groups
    return t in OWN_DATA or t not in STORE_BACKED and (by_type(card_of(t)) or {}).get('group') in own_groups()

def is_own(sub: dict) -> bool:
    "Is this source marked as the owner's own system - the switch when they set it, else its card's default."
    v = sub.get('own_system')
    if sub.get('type') in STORE_BACKED and sub.get('type') not in OWN_DATA: return False
    return own_default(sub.get('type')) if v is None or v == '' else v is True or str(v).lower() in ('1', 'true', 'on', 'yes')

def built_from(cfg: dict, store=None) -> list:
    "[{type, label, own}] - the sources one run reads, as render_report picks them, recorded on its row so its trust is provenance."
    if cfg.get('type') == 'assistant': return monitor_reads(cfg, store)
    subs = [s for s in (cfg.get('sources') or []) if s.get('type')] or [cfg]
    return [{'type': s.get('type') or 'rest', 'label': source_label(s, i), 'own': is_own(s)} for i, s in enumerate(subs, 1)]

# A MONITOR (type 'assistant', the owner 2026-11-27: "it says no trust on own system") reads the systems written on it (`watch_sources`), the
# saved reports it names (`watch_source_ids`) and, where it ticks one, Taskuary's blocks - everyone's mail, never his system. Its ideas carry
# its id in their key (report:<id>:idea:...), so one raised from his own database is as trusted as that database (origin.cites)
MAIL = {'type': 'taskuary', 'label': 'your mail and tasks', 'own': False}
def monitor_reads(cfg: dict, store) -> list:
    from .assistant import _ids, _inline
    from . import assistantblocks as blk
    def saved(i):
        try: c = json.loads((store.get_source(i) or {}).get('ConfigJson') or 'null') if store else None
        except (ValueError, TypeError): c = None
        return built_from(c) if isinstance(c, dict) and c.get('type') != 'assistant' else [{'type': 'report', 'label': f'saved report {i}', 'own': False}]
    out = (built_from({'sources': ws}) if (ws := _inline(cfg.get('watch_sources'))) else []) + [x for i in _ids(cfg.get('watch_source_ids')) for x in saved(i)]
    return out + ([MAIL] if store is None or blk.reads_taskuary(blk.resolve(store, cfg)) else [])


# the sources that put files on a run as they read (`_files`, render_report) - only these are handed the list, so no other
# executor ever sees a key it might pass along upstream
FETCHES_FILES = frozenset({'amazon_business_transactions'})


def run_source_parts(store, subs: list, files: list = None) -> list:
    """[(key, label, head, body)] - one per source, each run on its own connection and query. One
    source failing is reported in place - it never takes the whole report down. `key` is the name
    a prompt uses for it (source_key), so its rows can be placed where the prompt says. `files` is a
    RUN's list a source may add fetched files to (render_report)."""
    out = []
    for i, sub in enumerate(subs, 1):
        t, label = sub.get('type', 'rest'), source_label(sub, i)
        try:
            gate(store, sub)
            head, body = executor_for(t)(resolve_cfg(store, {**sub, '_files': files} if files is not None and t in FETCHES_FILES else dict(sub)))
        except Exception as e:
            head, body = 'FAILED', f'error: {str(e)[:400]}'
            logger.warning(f'report source "{label}" failed: {e}')
        out.append((source_key(sub, i), label, head, body))
    return out


def stack(parts: list) -> tuple:
    """(head, body) of several sources: the bodies under labeled headers, the AI pass downstream
    sees all of them at once."""
    return (' · '.join(f'{l}: {h}' for _, l, h, _ in parts)[:400],
            '\n\n'.join(f'=== {l} ({h}) ===\n{b}' for _, l, h, b in parts)[:BODY_CHARS])


# ── a prompt that names its sources ─────────────────────────────────────────────────────────────
# "One prompt on top" of every source is the rule, and it stays the rule. But a prompt that reads
# "[intacct.ap bills due] - anything over 10k? then check it against [taskuary.messages]" puts each
# source's rows WHERE the prompt talks about them, instead of all of them in a heap underneath (the
# owner, 2026-09-20: "insert into the prompt sections by data source"). The page writes the tokens
# (ReportsView's Insert source menu), this reads them. A source the prompt does not name is
# appended after it, exactly as before; a token naming nothing stays visible, so nobody reads a
# prompt that quietly lost a source.
TOKEN = re.compile(r'\[([a-z0-9_]+)\.([^\]\n]{1,80})\]', re.I)


def slug(s) -> str: return ' '.join(str(s or '').lower().split())


def source_key(sub: dict, i: int) -> str:
    """`type.label`, lower-cased and single-spaced - what the token in a prompt has to say to mean
    this source. Mirrored by ReportsView.sourceKey."""
    if sub.get('type') == 'taskuary' and str(sub.get('card') or '').strip(): return f"taskuary.{slug(sub['card'])}"   # a card's name, whatever it was labelled
    return f"{sub.get('type', 'rest')}.{slug(source_label(sub, i))}"


def substitute(prompt: str, sections: dict) -> tuple:
    """(the prompt with every named source's rows in its place, the keys it used, the tokens that
    named nothing). Case and spacing do not matter in a token; the brackets do."""
    used, missing = set(), []
    def swap(m):
        k = f'{m.group(1).lower()}.{slug(m.group(2))}'
        if k not in sections: missing.append(m.group(0)); return m.group(0)
        used.add(k); return f'\n{sections[k]}\n'
    return TOKEN.sub(swap, prompt or ''), used, missing


def names_sources(prompt: str) -> bool: return bool(TOKEN.search(prompt or ''))


def report_llm(store, cfg: dict, default_llm):
    """The brain THIS report asked for (cfg['ai_brain'] in /api/brains values, optional
    cfg['ai_model'] override) - a heavier model for the weekly review, the cheap tier for
    pings. Falls back to the caller's default (the triage brain) when unset or broken."""
    if not (cfg.get('ai_brain') or cfg.get('ai_model')): return default_llm
    from .llm import build_llm
    try: return build_llm(store, cfg.get('ai_brain') or None, cfg.get('ai_model') or None, job='report') or default_llm
    except Exception as e:
        logger.warning(f'report brain unavailable, using the default: {e}')
        return default_llm


JUDGE_AI = 'judge_ai'       # the app-wide "where runs go" brain; blank means the report's own


def judge_memory(store, cfg: dict = None) -> str:
    """What the owner has said they care about - and do not - as the routing judge reads it: the whole memory, as triage reads
    it (the owner, 2026-10-27: "triage needs the entire thing"). The judge read no memory at all, so a report finding about a process the owner had said they
    no longer care about went on to triage and made a task (the owner, 2026-10-27: "if I don't care about something the system knows it")."""
    from . import memory
    try: return memory.whole(store, 'triage', target=f"report:{(cfg or {}).get('title') or ''}")
    except Exception as e:
        logger.debug(f'the routing judge reads no memory this run: {e}')
        return ''


def memory_rule(learned: str) -> str:
    """The judge's paragraph on the owner's memory - the owner's own lines, read for what they mean, never matched as words."""
    if not str(learned or '').strip(): return ''
    return ('\n\nWhat the owner has said they care about, and what they do not (their memory - read it for what it means, not for its '
            'words): a run whose findings are all about something they said they do not care about - a legacy process they never switched '
            'off, a system that is no longer theirs - is a no for TRIAGE and ALERT. Anything else in the run is judged as it would be '
            'without this.\n' + learned.strip() + '\n')


def judge_for(store, cfg: dict, default_llm, learned: str = ''):
    """The judge THIS run gets, as a callable with the booleans contract, or the report's own brain.

    The report's brain writes the summary; the judge answers four yes/nos ABOUT it. They were one
    setting while both were chat models, because two settings could quietly differ. They are two now
    because only one of the two jobs can be done by a model that cannot write - which is the whole
    point of a decision model, not a shortcoming of one.
    """
    pick = str(store.get_setting(JUDGE_AI) or '').strip()
    if not pick: return default_llm
    cid = pick[10:] if pick.startswith('connector:') else ''
    row = store.get_connector(int(cid)) if cid.isdigit() else None
    from . import decide
    if not row or not decide.is_decision(row['Type']):
        # An ordinary brain picked for this job answers the same booleans through the same prompt.
        # It comes back wearing the judge's contract rather than as a raw brain, so `decide_for`
        # never has to guess which of the two kinds of thing it was handed.
        from .llm import build_llm
        try: brain = build_llm(store, pick, job='judge')
        except Exception as e:
            logger.warning(f"the routing judge brain is unavailable, using the report's own: {e}")
            return default_llm
        return chat_judge(brain, learned) if brain else default_llm

    def judge(state: str, ask: list, cfg_: dict):
        """None means this judge did not answer, which `decide` turns into an unjudged run."""
        full = store.get_connector(row['ConnectorId'], with_secret=True)
        # The instruction says what the decision IS and how to read the run; the criterion stays the
        # owner's own sentence, word for word, so `see the prompt` shows what is actually sent.
        # ...and for the lines that would make a task or ring the owner, what they said they do not care about (judge_memory)
        qs = {l: (f'Decide whether to {LINE_SAYS[l]}. {EVIDENCE_RULE}' + (memory_rule(learned) if l in ('triage', 'alert') else ''),
                  route_of(cfg_, l)[1]) for l in ask}
        try: got = decide.ask_card(full, state, qs)
        except Exception as e:
            logger.warning(f'the routing judge failed, so the run reaches the owner: {e}')
            return None
        # the probability is recorded and not thresholded twice - decide.YES already picked the line,
        # and a second knob here would be the confidence gate this deliberately does not have
        logger.info('routing judge: ' + ', '.join(f'{l}={p:.2f}' for l, (_b, p) in got.items()))
        return {l: b for l, (b, _p) in got.items()}

    return judge


def with_judge(chosen, default_llm, learned: str = '') -> dict:
    """The `decide` kwargs for an already-resolved judge - the one place that knows which road, so
    a caller judging many runs resolves once instead of rebuilding a brain per run."""
    return {'llm': default_llm, 'learned': learned} if chosen is default_llm else {'judge': chosen}


def decide_for(store, cfg: dict, res: dict, default_llm, memo: str = None) -> dict:
    """`decide` with this install's judge already resolved. `memo` names where a scheduled report keeps its judge's last answer: a run
    that came back saying what the last one said, under the same questions and the same memory, is not judged again (llm.standing) -
    an unchanged run skipped its summary and was still read by the judge, the owner's whole memory with it, every time it was due."""
    mem = judge_memory(store, cfg) if asks_ai(cfg) else ''
    kw = with_judge(judge_for(store, cfg, default_llm, mem), default_llm, mem)
    j = kw.get('judge') or (chat_judge(kw['llm'], mem) if kw.get('llm') else None)
    if memo and j:
        from .llm import standing
        # a judge's answer is a verdict on the whole run, never re-weighed on a few lines: small=False
        kw = {'judge': lambda state, ask, c: standing(store, memo, f'{judge_prompt(c)}\0{mem}', '\n'.join(map(str, (state, *ask))),
                                                       lambda u: j(state, ask, c), small=False)[0]}
    return decide(cfg, res, **kw)


def is_digest(cfg: dict) -> bool: return 'digest' in {cfg.get('type'), *(s.get('type') for s in cfg.get('sources') or [])}


def report_system(store, cfg: dict, charts: bool = False) -> str:
    """The system prompt of a report's AI pass. Rows from a database get the report summarizer;
    the Morning digest is the ASSISTANT speaking (digest.system: COUNSEL.md's voice and its honesty
    rules) - the owner (2026-08-30): a brief of counts is useless, make it the assistant's summary."""
    if cfg.get('type') == 'evening_inbox' or 'evening_inbox' in {s.get('type') for s in cfg.get('sources') or []}:
        from .evening import system
        return system(store)
    if cfg.get('type') == 'digest' or 'digest' in {s.get('type') for s in cfg.get('sources') or []}:
        from .digest import system
        return system(store)
    return AI_SYSTEM + (CHART_SYSTEM if charts else '')


# What a run says when its AI pass could not run at all. The raw data still files on the Timeline -
# it is the report, and the owner may want it - but a row whose own first line says it could not do
# the thing it exists for is not something to walk somebody through: three of them came out of the
# pipe one per turn on a fresh install (the 2026-09-03 break test). funnel.from_feed reads this.
# ...said in his words with the way past it, its rows under the raw mark the page folds away (walk 5, 2026-11-19: "(AI prompt set, but no active
# AI connector - raw data below)" over a page of evidence lines)
NO_BRAIN = 'No AI is connected, so this report could not be written'


def headline_from(summary: str, fallback: str) -> str:
    """What the run CONCLUDED, for the headline - or the row count, when it concluded nothing.

    A row count describes the INPUT. Once a prompt has read those rows it is the summary that
    says what was found, and the two can disagree flatly: an error check whose prompt discounts
    two known-divested facilities answers "all clear" under a headline reading "- 2 rows", which
    reads as two problems to the owner and to anything else that only sees the line (2026-09-22).

    Only a SHORT first line is promoted. A summary that opens with a paragraph is prose, not a
    verdict, and squeezing it into a headline would lose more than the count does.

    And only over a headline that is JUST a count. A multi-source run heads itself
    "cash: 3 rows - ledger: 7 rows - the box: FAILED", which names which source died; a summary
    saying "all good" over that would hide the failure, because the summary need never mention
    it. A headline already saying something specific is left alone.
    """
    keep = str(fallback or '')
    if '\u00b7' in keep or 'FAILED' in keep or not _LEADING_COUNT.match(keep):
        return keep
    first = next((l.strip(' #*_-\t') for l in str(summary or '').splitlines() if l.strip(' #*_-\t')), '')
    return first if 0 < len(first) <= 60 else keep



UNCHANGED = 'Nothing new since the last run: its sources returned the same rows, so the AI summary was not asked for again.'


def render_report(store, cfg: dict, llm=None, notes: list = None, files: list = None, mark: str = None, snapshot=None):
    """Run the executor(s), then (optionally) the AI pass: cfg['ai_prompt'] + a configured
    AI connector turn raw rows into the summary that lands on the timeline. The report may
    name its own brain and model (report_llm); `llm` is the default it falls back to.

    `notes` is a RUN asking (run_report_source; a preview and the Advisor's look leave it None): a source that could
    not be read is added to it as (label, why) and the run goes on over the rest, and when NO source could be read the
    run is Skipped with the reason instead of summarising nothing (the owner, 2026-10-21).

    `files` is a RUN's too: a source that fetches files while it reads (the Amazon Business report's invoice PDFs, as `_files`)
    adds {path, name, type} to it, and the run puts them on the report's message beside the spreadsheet (the owner, 2026-10-30)."""
    llm = report_llm(store, cfg, llm)
    subs = [s for s in (cfg.get('sources') or []) if s.get('type')]
    if subs:
        parts = run_source_parts(store, subs, files)
        bad = [(l, b[len('error: '):] if b.startswith('error: ') else b) for _, l, h, b in parts if h == 'FAILED']
        if notes is not None:
            if bad and len(bad) == len(parts): raise Skipped('Skipped: no source could be read - ' + '; '.join(f'{l}: {w}' for l, w in bad))
            notes += bad
        head, summary = stack(parts)
        sections = {k: f'=== {l} ({h}) ===\n{b}' for k, l, h, b in parts}
    else:
        t, run = cfg.get('type', 'rest'), executor_for(cfg.get('type', 'rest'))
        try:
            gate(store, cfg)
            mine = {**({'_unread': notes} if notes is not None else {}), **({'_files': files} if files is not None and t in FETCHES_FILES else {})}
            if t in ('digest', 'evening_inbox'):
                mine['_brief_snapshot'] = snapshot
            cfg = resolve_cfg(store, {**cfg, **mine} if mine else cfg)
            head, summary = run(cfg)
        except Skipped: raise
        except Exception as e:
            # a preview says the error as it came; Taskuary's own readers failing for any reason but the database is a
            # fault of this report, not a source that is down, and is said as it is too
            own = t in STORE_BACKED
            if notes is None or (own and not isinstance(e, sqlite3.Error)): raise
            raise Skipped("Skipped: Taskuary's own data could not be read - " + str(e)[:300] if own
                          else f'Skipped: {source_title(t)} could not be read - {plain_reason(e)}') from e
        sections = {source_key(cfg, 1): summary}
    # A SCHEDULED RUN WHOSE SOURCES SAY WHAT THEY SAID LAST TIME is not summarised again (the owner, 2026-11-10: "the ai limits as much as
    # possible to use ai"): the run still lands on its schedule, saying so, with the rows under it. `mark`: the setting holding the last data's hash
    seen = mark and hashlib.sha256(f"{cfg.get('ai_prompt')}|{summary}".encode('utf-8', 'replace')).hexdigest()
    if seen and cfg.get('ai_prompt') and llm and store.get_setting(mark) == seen:
        return head, f'{UNCHANGED}{RAW_MARK}{summary[:4000]}'
    # ...and past the day's ceiling for AI work nobody asked for at that moment, the scheduled run lands with its rows and says why (auto_held)
    from .brainroute import auto_held
    if mark and cfg.get('ai_prompt') and llm and (held := auto_held(store)):
        return head, f'No AI summary this run: {held}.{RAW_MARK}{summary[:4000]}'
    # ...and rows that changed AT ALL are answered again: an earlier answer under a list of the changed rows read as three unrelated
    # pieces, none of them saying whether the check passed (his live app, 2026-11-25 - it replaced the 2026-11-11 "updated since" road)
    if cfg.get('ai_prompt') and llm:
        try:
            # a prompt that names a source gets that source's rows in its place; the rest, and a
            # prompt that names none, are the data underneath, exactly as they always were
            instr, used, missing = substitute(cfg['ai_prompt'], sections)
            if missing: logger.warning(f'report prompt names sources this report does not have: {", ".join(missing)}')
            rest = '\n\n'.join(s for k, s in sections.items() if k not in used) if used else summary
            cap = DIGEST_AI_CHARS if is_digest(cfg) else AI_CHARS
            data = rest[:cap]
            if len(rest) > cap: data +='\n…(data truncated here - later rows were NOT shown to you)'
            charts = str(store.get_setting('report_images_enabled') or '1') == '1'
            with aiusage.asking('reports.summary'):
                ai = (llm(report_system(store, cfg, charts),
                          f"Instruction: {instr[:AI_CHARS]}\n\nData ({head}):\n"
                          + (data if rest.strip() else '(every source is placed in the instruction above)'),
                          max_tokens=SUMMARY_TOKENS) or '').strip()
        except Exception as e:
            raise RuntimeError(f'the AI summary failed: {str(e)[:300]}') from e
        # A SUMMARY THAT DID NOT HAPPEN IS A FAILED RUN, not a success with raw rows under a note: the
        # report exists for the summary (the owner, 2026-09-27)
        if not ai: raise RuntimeError('the model returned an empty summary - it may have spent its budget thinking. '
                                      'Try a shorter prompt, or a non-reasoning model for report summaries.')
        if seen: store.set_setting(mark, seen, 'report')
        return headline_from(ai, head), f"{ai}{RAW_MARK}{summary[:4000]}"
    if cfg.get('ai_prompt') and not llm:
        from . import words
        return head, f"{NO_BRAIN} - [connect one under {words.name('ai')}]({words.href('ai_apps')}) and it is written at its next run.{RAW_MARK}{summary}"
    return head, summary


def _cron_field(spec: str, lo: int, hi: int) -> set:
    """One cron field -> the set of matching values. Supports * , - and /step (numeric only)."""
    out = set()
    for part in str(spec).split(','):
        part, step = (part.split('/', 1) + ['1'])[:2]
        step = int(step)
        if step < 1: raise ValueError(f'{spec}: step must be at least 1')
        if part.strip() in ('*', ''): rng = range(lo, hi + 1)
        elif '-' in part: a, b = part.split('-', 1); rng = range(int(a), int(b) + 1)
        else: v = int(part); rng = range(v, v + 1)
        if any(x < lo or x > hi for x in rng): raise ValueError(f'{spec}: out of range {lo}-{hi}')
        # the step was parsed and never applied: */15 matched every minute, so a stepped report ran
        # on every poll (audit 2026-09-02)
        out.update(range(rng.start, rng.stop, step))
    return out


def cron_prev(expr: str, now: datetime):
    """The most recent minute matching a 5-field cron (min hour dom month dow) at or before
    `now`, scanning back up to 35 days - None when malformed or nothing matches. Vixie rule:
    dom and dow both restricted means EITHER may match. dow: 0 and 7 are Sunday."""
    try:
        parts = str(expr).split()
        if len(parts) != 5: return None
        mins, hrs, doms, mons, dows = (
            _cron_field(p, lo, hi) for p, (lo, hi) in zip(parts, ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))))
    except ValueError:
        return None
    dows = {0 if x == 7 else x for x in dows}
    dom_star, dow_star = parts[2] == '*', parts[4] == '*'
    t = now.replace(second=0, microsecond=0)
    for _ in range(35 * 24 * 60):
        cd = (t.weekday() + 1) % 7                        # python Mon=0 -> cron Sun=0
        day_ok = (t.day in doms if dow_star else cd in dows if dom_star
                  else (t.day in doms or cd in dows))
        if t.minute in mins and t.hour in hrs and t.month in mons and day_ok: return t
        t -= timedelta(minutes=1)
    return None


APP_SESSIONS, KEEP_SESSIONS = 'app_sessions', 10   # when Taskuary was actually RUNNING


def _span(d: timedelta) -> str: return span(d.total_seconds() / 60, exact=True)


def note_app_up(store, start: bool = False) -> None:
    """Record that the app is up. `start` opens a session; every heartbeat extends the last one.

    Taskuary is a WINDOW, and is_due already knows it: "a local app sleeps... a cron slot missed
    while closed fires on the next poll after reopening". Nothing WROTE that down, though, so the
    Assistant - which reads arrivals, not the scheduler - saw a 17-hour hole in a 140-minute
    report and called the scheduler dead when the app had simply been shut overnight (TQ-0451)."""
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    try: ss = json.loads(store.get_setting(APP_SESSIONS) or '[]')
    except (ValueError, TypeError): ss = []
    if not isinstance(ss, list): ss = []
    if start or not ss or not isinstance(ss[-1], dict): ss.append({'start': now, 'seen': now})
    else: ss[-1]['seen'] = now
    try: store.set_setting(APP_SESSIONS, json.dumps(ss[-KEEP_SESSIONS:]), 'system')
    except Exception as e: logger.warning(f'app uptime not recorded: {e}')


def _stamp(v):
    try: return datetime.fromisoformat(str(v)[:19].replace(' ', 'T'))
    except (TypeError, ValueError): return None


def uptime_words(store, days: int = 2, gap_minutes: int = 20) -> str:
    """When the app was CLOSED inside the window a check is reading, and how long it has been up.

    The fact that turns "silent for 17 hours" into "shut for 15 of them" - and "the 08:00 digest
    is 23 minutes late" into "the app opened at 08:19, so nothing has had its turn yet"."""
    try: ss = [s for s in json.loads(store.get_setting(APP_SESSIONS) or '[]')
               if isinstance(s, dict) and _stamp(s.get('start'))]
    except (ValueError, TypeError): return ''
    if not ss: return ''
    now, since, lines = datetime.now(), datetime.now() - timedelta(days=days), []
    for prev, cur in zip(ss, ss[1:]):
        shut, back = _stamp(prev.get('seen') or prev.get('start')), _stamp(cur['start'])
        # a heartbeat is not instant, so a restart is only a CLOSURE once it outlasts one
        if not (shut and back) or back < since or (back - shut) < timedelta(minutes=gap_minutes): continue
        lines.append(f'- closed {shut:%a %d %b %H:%M} -> {back:%a %d %b %H:%M} ({_span(back - shut)}): '
                     'no report could fire and no mail could arrive')
    up = _stamp(ss[-1]['start'])
    lines.append(f'- running since {up:%a %d %b %H:%M} ({ago_m((now - up).total_seconds() / 60, exact=True)})')
    return '\n'.join(lines)


def _ran_today(last_polled) -> bool:
    try: return str(last_polled)[:10] == datetime.now().strftime('%Y-%m-%d')
    except (TypeError, ValueError): return False


def _ran_this_week(last_polled) -> bool:
    """A WEEKLY brief should also greet you when you open the app - but the same brief seven
    launches running is the noise once_per_day was invented to stop, one rung up."""
    try: return (datetime.now() - datetime.fromisoformat(str(last_polled)[:19].replace(' ', 'T'))).days < 7
    except (TypeError, ValueError): return False


def times_a_day(cron: str) -> str:
    """A cron at a few set times of every day, said as the owner would - "twice a day: 7:30 and 16:30" (the Advisor's TWICE_A_DAY) - else ''."""
    m, h, *rest = (str(cron or '').split() + [''] * 5)[:5]
    if rest != ['*'] * 3 or not m.isdigit() or not all(x.isdigit() for x in h.split(',')): return ''
    hs = sorted({int(x) for x in h.split(',')})
    if len(hs) < 2: return ''
    at = [f'{x}:{int(m):02d}' for x in hs]
    return f"{'twice' if len(hs) == 2 else f'{len(hs)} times'} a day: {', '.join(at[:-1])} and {at[-1]}"


_DAYS = {'0': 'Sundays', '1': 'Mondays', '2': 'Tuesdays', '3': 'Wednesdays', '4': 'Thursdays', '5': 'Fridays', '6': 'Saturdays', '7': 'Sundays',
         '1-5': 'weekdays', '0,6': 'weekends', '6,0': 'weekends'}


def cron_words(cron: str) -> str:
    """A cron line as the owner says it - "Mondays at 08:00", "weekdays at 07:30", "day 1 of each month at 09:00", "every 15 minutes",
    "twice a day: 7:30 and 16:30" - for the shapes people write; the raw line for anything cleverer (a wrong paraphrase is worse than none)."""
    m, h, dom, mon, dow = f = (str(cron or '').split() + [''] * 5)[:5]
    if len(str(cron or '').split()) != 5: return f'cron {cron}'
    if (x := times_a_day(cron)): return x
    if h == dom == mon == dow == '*' and m.startswith('*/') and m[2:].isdigit(): return f'every {m[2:]} minutes'
    if m.isdigit() and h.startswith('*/') and h[2:].isdigit() and dom == mon == dow == '*': return f'every {h[2:]} hours at :{int(m):02d}'
    if not (m.isdigit() and h.isdigit() and mon == '*'): return f'cron {cron}'
    at = f'{int(h):02d}:{int(m):02d}'
    if dom == '*' and dow == '*': return f'daily at {at}'
    if dom == '*' and (dow in _DAYS or all(d in _DAYS for d in dow.split(','))):
        days = _DAYS.get(dow) or ', '.join(_DAYS[d] for d in dow.split(','))
        return f'{days} at {at}'
    if dom.isdigit() and dow == '*': return f'day {dom} of each month at {at}'
    return f'cron {cron}'


def schedule_words(cfg: dict) -> str:
    """A report's or a routine's WHOLE clock in one phrase, guard included - THE ONE PLACE it is said: the Reports list, the routine's
    editor, its task's header, the phone and the Assistant all read this (the API carries it as ScheduleWords). One routine read
    "daily 08:00" on its task, "every day at 08:00" in its editor and "daily at 08:00" in the list. Every surface that printed half
    of it invited the same misreading: "on startup" alone hid the Monday cron behind it, and "on every app start" said `every` while
    once_per_day was quietly dropping the repeats (TQ-0010)."""
    cap = (' (at most once a day)' if cfg.get('once_per_day') else
           ' (at most once a week)' if cfg.get('once_per_week') else '')
    parts = [cron_words(cfg['cron']) if cfg.get('cron') else '', f"daily at {cfg['daily_at']}" if cfg.get('daily_at') else '',
             f"every {cfg['every_minutes']} minutes" if cfg.get('every_minutes') else '',
             f'on app start{cap}' if cfg.get('on_startup') else '']
    clock = ' + '.join(p for p in parts if p)
    # ...and when a mail starts it too (workflows.from_mail): the clock alone said "run it by hand" over a job a mail starts
    if str(cfg.get('on_mail') or '').strip(): return f'{clock}, and when a mail like the one described arrives' if clock else 'when a mail like the one described arrives'
    return clock or 'no schedule - run it by hand'


def schedule_error(cfg: dict) -> str | None:
    """Why the scheduler could not run this clock, in plain words - or None when it can. A report saved with "daily at 7am" was
    confirmed "saved - enabled and scheduled" and then never ran at 7, because _daily_slot cannot read "7am" (the 2026-10-21 UI
    audit, B3). The editors pick the time from a list now; this is the same rule at the door, so no other road saves one either."""
    if cfg.get('daily_at') and _daily_slot(cfg, datetime.now()) is None:
        return f'"{cfg["daily_at"]}" is not a time the schedule can read - pick one like 07:00'
    if cfg.get('every_minutes'):
        try: ok = float(cfg['every_minutes']) > 0
        except (TypeError, ValueError): ok = False
        if not ok: return f'"{cfg["every_minutes"]}" is not a number of minutes'
    if cfg.get('cron'):
        p = str(cfg['cron']).split()
        try:
            if len(p) != 5: raise ValueError
            for f, (lo, hi) in zip(p, ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))): _cron_field(f, lo, hi)
        except ValueError: return f'"{cfg["cron"]}" is not a schedule the app can read - five fields, like 0 8 * * 1-5'
    return None


def runs_per_day(cfg: dict) -> float:
    """How many times this report fires in an average day - the multiplier on one run's token cost,
    for the Assistant's cost card (/api/assistant/blocks).

    A FLOAT, because the honest answer often is one: a weekly cap is 1/7 of a day's cost, and
    returning 1 for it quoted a weekly brief at seven times what it costs. A weekday cron is
    likewise counted over the week it runs in, not over the weekdays alone."""
    n = 0.0
    try:
        if cfg.get('every_minutes'): n += max(1, 1440 // max(1, int(cfg['every_minutes'])))
    except (TypeError, ValueError): pass
    if cfg.get('daily_at'): n += 1
    if cfg.get('cron'):
        try:
            p = str(cfg['cron']).split()
            if len(p) == 5:
                slots = len(_cron_field(p[0], 0, 59)) * len(_cron_field(p[1], 0, 23))
                days = len({d % 7 for d in _cron_field(p[4], 0, 7)}) if p[4] != '*' else 7
                n += slots * days / 7
        except ValueError: pass
    if cfg.get('on_startup'): n += 1                      # one launch a day is the assumption; it is a floor, not a promise
    if cfg.get('once_per_week'): n = min(n, 1 / 7)
    elif cfg.get('once_per_day'): n = min(n, 1)
    return round(n, 3)


WHOLE_UP_TO = 4     # runs a day: a look booked at a few times of day reads whole; one on a short interval asks on what moved (llm.standing)


def reads_whole(cfg: dict, trigger: str = 'schedule') -> bool:
    """Does this Advisor look read everything afresh? Run now always (the owner asked); a clock's look when its report runs at most WHOLE_UP_TO
    times a day - the twice-a-day Advisor's two looks are the full run the owner asked for (2026-11-12: "make sure the full advisor run
    happens"), never cut to "nothing changed" or a short check. A half-hourly one keeps its guards: most of its looks find nothing moved."""
    return trigger != 'schedule' or runs_per_day(cfg) <= WHOLE_UP_TO


def _daily_slot(cfg: dict, now: datetime):
    """Today's `daily_at` moment, or None when it is absent or unreadable. Tolerant of what people
    type: '8' and '8:30' both parse, and garbage is a report on the daily default rather than an
    unpack error killing the WHOLE poll thread (it did)."""
    try:
        hh, mm = (str(cfg['daily_at']).strip() + ':0').split(':')[:2]
        return now.replace(hour=int(hh), minute=int(mm or 0), second=0, microsecond=0)
    except (KeyError, TypeError, ValueError):
        return None


def _slot_ahead_today(cfg: dict, now: datetime) -> bool:
    """Is this report's own clock going to serve it again before midnight? A capped report defers
    to its slot rather than pre-empting it on a launch. `every_minutes` has no slot - it is an
    interval, and an overdue one fires on this very poll anyway."""
    due = _daily_slot(cfg, now)
    if due is not None: return now < due
    if cfg.get('cron'):
        # the last cron minute of TODAY: later than now means one is still coming (no cron_next needed)
        last_today = cron_prev(cfg['cron'], now.replace(hour=23, minute=59, second=0, microsecond=0))
        return last_today is not None and last_today > now
    return False


def is_due(cfg: dict, last_polled, startup: bool = False) -> bool:
    now = datetime.now()
    # once_per_day/week is the REPORT's cap, not the launch's. It used to be read only inside the
    # startup arm below, so the Morning digest greeted a 07:07 launch and then ran AGAIN at its
    # 08:00 slot - "at most once a day" printed on a clock that fired twice (TQ-0589).
    if ((cfg.get('once_per_day') and _ran_today(last_polled))
            or (cfg.get('once_per_week') and _ran_this_week(last_polled))): return False
    # on_startup is local-first scheduling: the app is a window you open, so "when I open
    # it" is a real schedule. Due exactly once per launch - never on the 10-minute auto-sync,
    # and a cron time it would have missed while closed is not its problem.
    # on_startup ALONE is "once per launch, never on the clock"; on_startup beside a schedule is
    # BOTH - the Morning digest runs when the app opens and again on its interval
    # ...but a BRIEF is once a day. on_startup on the Morning digest filed a fresh copy on every
    # launch - ten identical briefs in two days, which is the noise that made it unreadable (the
    # owner, 2026-08-30). once_per_day keeps the "you opened the app, here is today's" behaviour
    # and drops every repeat.
    if cfg.get('on_startup'):
        # When a launch and a slot could both serve today, the SLOT wins: the later brief reads
        # the same day from further along it (the owner, 2026-09-14: "we should only have the
        # latest one"). So a capped report whose own time is still ahead today sits the launch
        # out. Uncapped, "on app start" still means every start; and a slot that already passed
        # unserved makes the launch the catch-up it always was.
        capped = cfg.get('once_per_day') or cfg.get('once_per_week')
        if startup and not (capped and last_polled and _slot_ahead_today(cfg, now)): return True
        if not any(cfg.get(k) for k in ('cron', 'every_minutes', 'daily_at')): return False
    # A first-run dashboard report is useful immediately; a time-specific ritual is not. The
    # seeded evening brief uses this flag so installing at 9am does not file an "evening" report
    # before breakfast, while installing after its local slot still runs it that day.
    if not last_polled and cfg.get('first_run_at_schedule') and (due := _daily_slot(cfg, now)):
        return now >= due
    # no clock at all is "run it by hand" - what every surface says it is (schedule_words)
    if not any(cfg.get(k) for k in ('cron', 'every_minutes', 'daily_at')): return False
    if not last_polled: return True
    try: last = datetime.fromisoformat(str(last_polled)[:19].replace(' ', 'T'))
    except ValueError: return True
    if cfg.get('cron'):
        # due when a scheduled minute passed since the last run. A local app sleeps: a cron
        # slot missed while closed fires on the next poll after reopening, once, not N times.
        prev = cron_prev(cfg['cron'], now)
        if prev is not None: return prev > last
        # malformed expression: fall through to the daily default, never a dead report
    if cfg.get('every_minutes'):
        try: return (now - last).total_seconds() >= float(cfg['every_minutes']) * 60
        except (TypeError, ValueError): pass               # 'every 30' typed as words: daily default
    if (due := _daily_slot(cfg, now)) is not None:
        # ...a ROUTINE missed while the app was closed runs once at the next start (the owner, 2026-10-29), even before today's slot -
        # yesterday's job is still owed. A report keeps waiting for today's: a fresher read serves it better than a late one
        from .workflows import is_workflow
        return (now >= due and last < due) or (is_workflow(cfg) and last < due - timedelta(days=1))
    return False


LAST_RUN = 'report_last_run:'      # setting per source: what its last run did (the Reports tab shows it)


def last_runs(store) -> dict:
    """{source id: record} for every report that has run - when, how long, what it read, what came out."""
    out = {}
    for k, v in store.get_settings().items():
        if not k.startswith(LAST_RUN): continue
        try: out[int(k[len(LAST_RUN):])] = json.loads(v)
        except (ValueError, TypeError): continue
    return out


def run_report_source(store, src: dict, llm=None, trigger: str = 'schedule') -> dict:
    """Execute one due report and file it on the timeline - and leave a record of the run on the
    source (LAST_RUN): when, how long, what it read, what it reviewed, what it posted or why it
    stayed quiet. A quiet assistant check posts NOTHING, so without this there was no way to see
    what it had looked at (the owner, 2026-08-30: 'want to see the last run... what data is processed')."""
    t0, cfg = time.time(), json.loads(src.get('ConfigJson') or '{}')
    rec = {'at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'type': cfg.get('type') or 'rest', 'title': cfg.get('title') or src['Address'],
           'trigger': trigger}
    def keep():
        # the newest run rides on the row (LAST_RUN); every run joins the history (report_run) - the
        # owner (2026-08-30): "a history of runs... to see what it processed and why it created certain things"
        store.set_setting(f"{LAST_RUN}{src['SourceId']}", json.dumps(rec, default=str), 'report')
        try: store.add_report_run(src['SourceId'], rec)
        except Exception as e: logger.warning(f'report run history not kept for {src["Address"]}: {e}')
    try:
        out = _run_report_source(store, src, cfg, llm, trigger)
    except Exception as e:
        rec.update({'ms': int((time.time() - t0) * 1000), 'failed': True, 'error': str(e)[:600]})
        keep(); raise
    # a workflow run as steps keeps its own run row and last run, step by step as it works (flow.execute)
    # A busy task started no new run. Its eventual result still belongs to the existing row.
    if out.get('flow') or out.get('busy'): return out
    if out.get('task_id'): rec['task_id'] = out['task_id']
    rec.update({'ms': int((time.time() - t0) * 1000), 'subject': out.get('subject'), 'message_id': out.get('message_id'),
                'failed': bool(out.get('failed', run_failed(out.get('subject')))), 'files': out.get('files'),
                'said': out.get('said'), 'reviewed': out.get('reviewed'), 'inputs': str(out.get('inputs') or '')[:INPUTS_KEPT],
                'lines': out.get('lines') or [], 'summary': str(out.get('summary') or '')[:2000]})
    # A run that fails by RETURNING a FAILED subject never raised, so the except branch above - the only
    # place that filled `error` - never ran, and the row was written Failed=1 with Error NULL. Everything
    # that reports a failure reads `error` (store.report_runs, concierge.facts' LAST RUNS line), so the
    # chat could only say "FAILED:" with nothing after it while the cause sat in `summary` all along
    # (the owner, 2026-09-07: "fix teh null why it failed").
    if rec['failed'] and not rec.get('error'):
        why = str(out.get('error') or out.get('summary') or out.get('said') or '').strip()
        rec['error'] = (why[:600] or f"the run reported {out.get('subject') or 'FAILED'} without saying why")
    # a run that worked without some of its sources carries their names and why where every run's error shows: the run
    # history's line, and the bell's "<report> ran without <source>" (problems.collect reads it as the detail)
    elif out.get('note'): rec['error'] = str(out['note'])[:600]
    keep()
    return out


def _run_report_source(store, src: dict, cfg: dict, llm=None, trigger: str = 'schedule') -> dict:
    """Execute one due report (executor + optional AI pass) and file it on the timeline.
    Errors file visibly too."""
    title = cfg.get('title') or src['Address']
    def busy(out):
        return {'busy': True, 'message_id': None, 'subject': f"{title} - not started: {out['ref']} is still working", 'files': 0, 'said': 0,
                'summary': f"the last run, {out['ref']}, is still working - one run at a time", 'task_id': out['task_id']}
    # A WORKFLOW is not run here and not filed as a report: it is handed to its worker as a task with the definition and this
    # run's context, through the usual start gates (workflows.run, PW-204) - a coding one with its checkout too. That one used to
    # stay here, a one-shot CLI filed under Reports, while its Run now made a task (the owner, 2026-10-16: "if it runs on schedule
    # it should also show up as task")
    from . import workflows
    if workflows.is_workflow(cfg) and cfg.get('type') == 'agent':
        out = workflows.run(store, src, actor='schedule' if trigger == 'schedule' else 'owner', trigger=trigger)
        who = 'coding' if out['kind'] == 'coding' else 'regular'
        if out.get('busy'): return busy(out)
        if out.get('steps'):
            return {'message_id': None, 'subject': f"{title} → {out['ref']} (steps)", 'files': 0, 'said': 0, 'flow': True,
                    'summary': f"running its steps as {out['ref']} ({trigger})", 'task_id': out['task_id']}
        return {'message_id': None, 'subject': f"{title} → {out['ref']} ({who} agent, {trigger})", 'files': 0, 'said': 0,
                'summary': f"handed to the {who} agent as {out['ref']} ({trigger})", 'task_id': out['task_id']}
    # A DASHBOARD is looked at, not read: its sources re-run and its rows are kept, one row under Reports says it is fresh -
    # no AI, no triage, no send (dashboards.py)
    if cfg.get('type') == 'dashboard':
        from . import dashboards
        return dashboards.file_run(store, src, cfg, trigger)
    logger.debug(f'report run: {title} ({cfg.get("type", "rest")}, ai={bool(cfg.get("ai_prompt"))})')
    # A REPORT THAT WRITES TO A SYSTEM RUNS THAT WRITE ONLY WHERE HE ALWAYS APPROVED IT (the owner, 2026-11-25: "saved report can write on
    # schedule if you authorize it on setup"): a write step he has not is a routine's write - its run is a task, and the write its card with
    # "Always approve this step" on it (flow.grant); once pressed, its runs land here as every report's do
    from . import flow
    if flow.held_writes(store, src.get('SourceId'), cfg):
        out = workflows.run(store, src, actor='schedule' if trigger == 'schedule' else 'owner', trigger=trigger)
        if out.get('busy'): return busy(out)
        return {'message_id': None, 'subject': f"{title} → {out['ref']} (its write waits for your yes)", 'files': 0, 'said': 0, 'flow': True,
                'summary': f"its write waits for your yes on {out['ref']} ({trigger})", 'task_id': out['task_id']}
    if cfg.get('type') == 'zoho_monthly_invoices':
        from .invoice_workflow import run_report
        return run_report(store, src, cfg)
    failed_model = None
    if cfg.get('type') == 'assistant':
        # not a report row: the assistant posts its own kind of row (ideas with buttons and state),
        # on this report's schedule and with this report's prompt as its instruction - but it is
        # routed by the same card as every report, and what leaves the building (_after) is shared
        from . import assistant
        from . import assistantblocks as blk
        chosen = blk.resolve(store, cfg)
        # the day's job ideas land BEFORE the clock's look, which carries them (assistant.job_ideas: once a day, by its own rule) - and before
        # Run now, asked whole: the post's ideas come only from that look, and Run now never ran it (walk 18: "nothing new to post" all walk,
        # while the post's own notes saw a price read ten times too high)
        assistant.job_ideas(store, wait=True, asked=trigger != 'schedule')
        out = assistant.run(store, report_llm(store, cfg, llm), force=True, instruction=cfg.get('ai_prompt'),
                            watch_source_ids=cfg.get('watch_source_ids') or [], watch_sources=cfg.get('watch_sources') or [],
                            systems_only=not blk.reads_taskuary(chosen), blocks=chosen,
                            report_id=src.get('SourceId'), report_title=title, asked=reads_whole(cfg, trigger),
                            always_post=route_of(cfg, 'timeline')[0] == 'always',
                            # the judge reads the lines BEFORE they post: a post the card would have
                            # held back is not quiet once it is on the Timeline (2026-09-20)
                            judge=lambda lines, n: decide_for(store, cfg, read_result(title, lines, False, n), report_llm(store, cfg, llm)))
        said = int(out.get('said') or 0)
        # ...and which of the three the look was - "nothing changed", "checked 2 changed facts - no change", "rebuilt" - where the run is read
        if (look := (out.get('reviewed') or {}).get('look')): out = {'summary': f'Model: {look}.', **out}
        # a model pass that failed is a FAILED run, filed below like any report's (R2)
        if out.get('failed'): failed_model = out.get('error') or 'the model pass failed'
    if cfg.get('type') == 'assistant' and not failed_model:
        # a report configured to read nothing posts nothing, and the run history says so in words
        if out.get('reads_nothing'):
            return {'message_id': None, 'subject': f'{title} - read nothing', 'files': 0, **out}
        lines = '\n'.join(str((l or {}).get('text') or '') for l in (out.get('lines') or []))
        # ONE judgement per run. The post's own decision covers the alert and the send as well; a run
        # with nothing to say asked nobody, and an AI line over nothing is a no - rules still read it
        d = out.get('decided') or decide(cfg, read_result(title, lines, False, said), judge=lambda *_: None if said else {})
        subject = f'{title} - {said} line(s)'
        err = _after(store, src, cfg, d, title, subject, lines, out.get('message_id'))
        return {'message_id': out.get('message_id'), 'subject': subject, 'files': 0, **out, **err}
    notes = []          # the sources this run had to go without, (label, why) - render_report fills it
    fetched = []        # files a source fetched as it read (an invoice PDF), to go on the report's message
    snapshot = {}
    try:
        if failed_model: raise RuntimeError(failed_model)
        head, summary = render_report(store, cfg, llm, notes=notes, files=fetched, snapshot=snapshot,
                                      mark=f"report_read_mark:{src['SourceId']}" if trigger == 'schedule' else None)
        subject, body = f'{title} — {head}', summary
    except NothingToReport as e:
        return {'message_id': None, 'subject': f'{title} — nothing to report on', 'files': 0, 'said': 0, 'failed': False, 'summary': str(e)}
    except Exception as e:
        # a skip IS its reason ("Skipped: no mailbox is connected"), never "Report error: Skipped: ..."
        head, subject, body = 'FAILED', f'{title} — FAILED', str(e)[:600] if isinstance(e, Skipped) else f'Report error: {str(e)[:500]}'
        logger.warning(f'report {src["Address"]} failed: {e}')
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    # the CHART: line is an instruction to Taskuary about what to draw, not prose for the reader:
    # artifacts reads it off `body`, and what gets filed is the summary without it
    from .artifacts import strip_directive
    failed, text = run_failed(subject), strip_directive(body)
    # A FAILED RUN IS THE BELL'S (the owner, 2026-09-28): no row on the rail and never a task, a ping or a
    # send - the run history keeps it and problems.collect reads it from there
    if failed:
        return {'message_id': None, 'subject': subject, 'files': 0, 'said': 0, 'failed': True, 'error': body, 'summary': text[:2000]}
    # the sources it went without are said on the report itself too, its first line - on the card where it is read (2026-10-21)
    if notes: text = f'{unread_note(notes)}\n\n{text}'
    d = decide_for(store, cfg, read_result(head, text, failed), report_llm(store, cfg, llm),
                   memo=f"report_judge_mark:{src['SourceId']}" if trigger == 'schedule' else None)
    # ONLY A RUN THE TRIAGE LINE SENDS IS TRIAGED (the owner, 2026-10-16, reversing D1 of 2026-09-28): "most reports should not
    # go through triage ... if it's always show up then it's just a report fyi, not a optional if this happens, then triage then
    # fix type of thing." A daily summary triaged as mail had its line about an open thread read as that task, and the whole run
    # joined it. Off the line, the run is a row under Reports and nothing else - it can never open or join a task. On it, it is
    # a MESSAGE read under TRIAGE.md with the report's brief (classify_intent's `watch`): a task if it needs fixing, else a row
    from .ingest import ingest_message
    is_digest = 'digest' in {cfg.get('type'), *(s.get('type') for s in cfg.get('sources') or [])}
    # ...except the MORNING DIGEST, which is the assistant's brief on the opening screen, not an arrival: every line of it
    # retells work that already has its own row, so judging it as mail only ever made a duplicate of that work - triage
    # flipped to "task" on two runs (TQ-0938, TQ-1038: "Review today's meetings and waiting work", urgent, on the rail
    # above the very items it listed) and the owner, 2026-10-12: "should not be a task"
    # ...and A SCHEDULED RUN THAT SAYS WHAT ITS LAST RUN SAID IS NOT TRIAGED AGAIN (the owner, 2026-11-11: "if nothing changed in raw
    # stuff ... just run it on changes"): the last run was read under the whole guide and memory, and these are its words again. It lands
    # as the run it is, under Reports; a run with other words, and one the owner asked for, is read as before
    seen = hashlib.sha256(f"{subject}|{text}|{work_brief(cfg) or ''}".encode('utf-8', 'replace')).hexdigest()
    tkey = f"report_triage_mark:{src['SourceId']}"
    same = trigger == 'schedule' and d['triage'] and (text.startswith(UNCHANGED) or store.get_setting(tkey) == seen)
    if same: logger.info(f'report {title}: the same words as its last run - not triaged again')
    elif trigger == 'schedule' and d['triage'] and not is_digest: store.set_setting(tkey, seen, 'report')
    meta = {'built_from': built_from(cfg)}
    if snapshot: meta['brief_snapshot'] = snapshot
    out = {} if is_digest or same or not d['triage'] else ingest_message(store, msg={'external_id': f'report:{src["SourceId"]}:{stamp}', 'channel': 'report',
                                     'subject': subject, 'body': text, 'from_name': title,
                                     'conversation_id': f'report:{src["SourceId"]}', 'sent_at': stamp,
                                     'source_link': cfg.get('link'), 'source_name': title, 'mail_meta': meta,
                                     'watch_for': work_brief(cfg) or None}, llm=llm,
                         # no brain to triage with is a plain row under Reports, never "triage failed" on every run
                         file_only=llm is None)
    mid = out.get('message_id')
    if not mid:
        mid = store.add_message({'TaskId': None, 'ExternalId': f'report:{src["SourceId"]}:{stamp}:feed',
                                 'ConversationId': f'report:{src["SourceId"]}', 'Channel': 'report',
                                 'SourceName': title, 'Subject': subject, 'FromName': title, 'SentAt': stamp,
                                 'BodyText': text, 'SourceLink': cfg.get('link'), 'Status': 'feed',
                                 'MailMetaJson': json.dumps(meta)})
        # ...and why it was not triaged, on its route row like every other arrival's (ingest.day_count)
        store.add_route(mid, None, 'feed', None, 'the morning digest - never triaged' if is_digest else
                        'the same words as its last run - not triaged again' if same else "its triage line did not send it to triage", [], 'report')
    # the rows are the report: hand back the spreadsheet to open and the chart to look at
    try:
        from .artifacts import attach_report_output, attach_files
        made = attach_report_output(store, mid, title, body) + attach_files(store, mid, fetched)
    except Exception as e:
        made = []
        logger.warning(f'report artifacts for {title} failed: {e}')
    # put down only AFTER the files are on it: the read receipt fingerprints the row WITH its attachments, so a
    # run put down first was a different row by the time it settled and every held-back "all clear" came back unread
    # ...and the MORNING DIGEST lives on the opening screen now, folded under what changed (since.digest - the owner, 2026-10-08:
    # "morning digest is usually stale when you get to it since it comes after the tasks"): its row is read as it lands
    if (not d['timeline'] or is_digest) and not (store.get_message(mid) or {}).get('TaskId'):
        from . import funnel
        # ...and a row that will not settle is not a failed run: the report is written and saved by now (TQ-1251: a digest four
        # minutes in the making was logged as failed because mail kept landing while its own row settled)
        try: funnel.settle(store, f'report:{mid}', 'done', 'report')
        except Exception as e: logger.warning(f'reports: {title} ran, but its row was not put down - {e}')
    expire_previous_runs(store, src, cfg, mid)
    store.audit('message', mid, 'report', 'report', 'agent', title)
    err = _after(store, src, cfg, d, title, subject, text, mid)
    # the digest report is ALSO what keeps DIGEST.md alive: the Timeline row, and the doc Settings shows
    if not failed and 'digest' in {cfg.get('type'), *(s.get('type') for s in cfg.get('sources') or [])}:
        from .digest import HEADER
        store.save_doc('digest', f'{HEADER}_refreshed {stamp[:16]}_\n\n{text}\n', 'digest')
    return {'message_id': mid, 'subject': subject, 'files': len(made), 'summary': text, 'failed': failed,
            **({'note': unread_note(notes)} if notes else {}), **err}


def _after(store, src: dict, cfg: dict, d: dict, title: str, subject: str, text: str, mid=None) -> dict:
    """What leaves the building, on its own lines: the send to the report's recipients and the alert
    to the owner. Each answers for itself - a run that did not post still alerts when its alert line
    says so (the owner, 2026-09-27: "the alert decides for itself") - and a report the owner muted
    does not ping them either."""
    err = {}
    if d['send'] and (cfg.get('deliver') or {}).get('to'):
        if e := _deliver(store, src, cfg, title, subject, text, mid): err['deliver_error'] = e
    if d['alert'] and str((cfg.get('alert') or {}).get('to') or '').strip() and not report_muted(store, title, subject):
        if e := alert_or_file(store, src, cfg, d['why'] or 'the report ran', subject, text): err['alert_error'] = e
    return err


def report_muted(store, title: str, subject: str) -> bool:
    """Does one of the owner's mutes cover this report? A mute is "never show me these again", so it
    covers the alert and the morning brief as well as the rail (the owner, 2026-09-27)."""
    from . import funnel
    i = {'who': title, 'title': subject, 'lane': 'report'}
    return any(funnel.muted(r, i) for r in funnel.mutes(store))


# ── where a run goes: one card, four lines ─────────────────────────────────────────────────
# Every report answers the same four questions about every run - Reports, alert, send, triage -
# and each line is one of four answers: every run, ask the AI, when a rule trips, or never.
#
# This is the ONLY rule set. Reports saved before the card existed were routed by `reach`, an alert
# condition and a `triage` switch, and the Advisor by a third default of its own; three readings of
# one run is how the phone, the Timeline and the page came to disagree (the owner, 2026-09-27: one
# rule set, converted exactly - from_old_rules, run once by store.migrate_report_routes).
#
# A RULE is not a prompt, and stays. "Spend over 500" is arithmetic on the headline's number
# (teller, simplefin, markets lead with it), and a model asked to compare numbers is the one thing a
# rule does better (the 2026-09-08 finance design's numeric alerts).
ALERT_WHEN = ('nothing_came_back', 'something_came_back', 'fewer_than', 'more_than', 'contains', 'missing')
_LEADING_COUNT = re.compile(r'\s*(\d[\d,]*)\b')
ROUTE = ('always', 'ai', 'rule', 'never')
LINES = ('timeline', 'alert', 'send', 'triage')
# What a line nobody set means. A report you set up lands under Reports every run unless you say
# otherwise, and delivery has always gone out every run. The interruption stays off until it is asked
# for, and so does triage: a report is news to read, and only a monitor - one that speaks when
# something fails - is "if this happens, then triage, then fix" (the owner, 2026-10-16).
LINE_DEFAULT = {'timeline': 'always', 'send': 'always', 'alert': 'never', 'triage': 'never'}
# ...except the Assistant: a voice that checks in every half hour, and "every run" from a voice is
# noise (the owner, 2026-09-20: "only show up when the assistant has an idea that matters, not always").
ASSISTANT_WHEN = ('it has an idea that matters: something I would act on or need to know today, '
                  'not a status note or a restatement of what is already in front of me')
# What each line is, in the words the judge is given. `alert` is whichever live channel the owner
# picked, as often email as WhatsApp; what makes it an alert is that it skips Review.
LINE_SAYS = {'timeline': "show it under Reports on the owner's work rail as news to read",
             'alert': "reach the owner right away, on whichever channel they chose",
             'send': 'send the report out to the people it is addressed to',
             'triage': 'let triage judge the run - it decides whether it needs a task, and makes none for what an open task already covers'}
JUDGE_TOKENS = 60                 # four bare yes/nos


def default_route(cfg: dict) -> dict:
    """The card a report gets when nobody has set a line. Every Advisor asks before it posts, the one
    watching systems too: "every run" had it post "I checked and found nothing" every half hour (D5, the
    owner 2026-09-28: "default to not show up at all if nothing found")."""
    # ...and its ideas are each triaged as they are said (assistant.triage_ideas) - a voice speaks only when it has something,
    # and an idea links to the task it names rather than joining it, so the Advisor's triage line starts on
    ask = cfg.get('type') == 'assistant'
    return {l: ({'how': 'ai', 'when': ASSISTANT_WHEN} if ask and l == 'timeline' else {'how': 'always'} if ask and l == 'triage'
                else {'how': LINE_DEFAULT[l]}) for l in LINES}


def route_of(cfg: dict, line: str) -> tuple:
    """(how, the sentence) for one line. A line asking the AI with nothing to judge by, or a rule with
    no condition, is a question nobody can answer - so it means the line is simply on."""
    r = (cfg.get('route') or {}).get(line) or default_route(cfg)[line]
    how, when = str(r.get('how') or '').strip().lower(), str(r.get('when') or '').strip()
    if how not in ROUTE: how = default_route(cfg)[line]['how']
    # ...but TRIAGE asked of an AI that has nothing to judge by is not triaged (decided 2026-11-12): triage makes work, and a run reaches it
    # only where its line says so
    if how == 'ai' and not when: return ('never' if line == 'triage' else 'always'), ''
    if how == 'rule':
        if str(r.get('rule') or '').strip().lower() not in ALERT_WHEN: return 'always', ''
        return 'rule', rule_words(r)
    return how, when


def full_route(cfg: dict) -> dict:
    """All four lines written down, for the page and for storage: the card shows what runs."""
    return {l: dict((cfg.get('route') or {}).get(l) or default_route(cfg)[l]) for l in LINES}


def rule_words(r: dict) -> str:
    """A rule as the sentence the card and the alert say."""
    n, text = r.get('count') or 0, str(r.get('text') or '').strip()
    return {'something_came_back': 'anything came back', 'nothing_came_back': 'nothing came back',
            'fewer_than': f'fewer than {n} came back', 'more_than': f'more than {n} came back',
            'contains': f'it mentions "{text}"', 'missing': f'it never mentions "{text}"'}.get(str(r.get('rule') or '').lower(), '')


LINE_NAMES = {'timeline': 'Reports', 'alert': 'alert', 'send': 'sent out', 'triage': 'triage'}


def route_words(cfg: dict) -> str:
    """Where this report's runs go, in the card's own words - the one describer the page, the chat and
    the app facts all read, so none of them states the route its own way."""
    say = lambda h, w: {'always': 'every run', 'never': 'never', 'ai': f'the AI decides - {w}', 'rule': f'when {w}'}[h]
    # triage is said only when it is on: "triage: never" on every daily report is a line about nothing
    return '; '.join(f'{LINE_NAMES[l]}: {say(*route_of(cfg, l))}' for l in LINES
                     if (l != 'send' or (cfg.get('deliver') or {}).get('to')) and (l != 'triage' or route_of(cfg, l)[0] != 'never'))


def run_lands(cfg: dict) -> str:
    """Where a run started by hand will show, said before it runs. "It comes back here" was a promise that a run routed
    off the Timeline, or one that failed, never kept - a failure is the bell's alone (decide)."""
    how, w = route_of(cfg, 'timeline')
    where = {'always': 'Its result shows under Reports when it is done',
             'ai': 'Its result shows under Reports only if the AI judges it worth your time; otherwise only its run history keeps it',
             'rule': f'Its result shows under Reports only when {w}; otherwise only its run history keeps it',
             'never': 'It is set to post nothing under Reports - the run is kept in its history on the Reports page'}[how]
    return f'{where}. If it fails, the bell says why.'


def set_line(cfg: dict, line: str, how: str, when: str = '', rule: str = '', count=None, text: str = '') -> dict:
    """One line of the card changed, the other three as they were. Refuses what no line can mean."""
    if line not in LINES: raise ValueError(f'a route line is one of {", ".join(LINES)} - not {line or "nothing"}')
    if how not in ROUTE: raise ValueError(f'a line goes {", ".join(ROUTE)} - not {how or "nothing"}')
    if how == 'ai' and not str(when or '').strip(): raise ValueError('say what the AI should look for')
    if how == 'rule' and rule not in ALERT_WHEN: raise ValueError(f'a rule is one of {", ".join(ALERT_WHEN)}')
    new = {'how': how, **({'when': when.strip()} if how == 'ai' else {}),
           **({'rule': rule, **({'count': count} if count not in (None, '') else {}), **({'text': text} if text else {})} if how == 'rule' else {})}
    return {**cfg, 'route': {**full_route(cfg), line: new}}


def asks_ai(cfg: dict) -> bool: return any(route_of(cfg, l)[0] == 'ai' for l in LINES)


def work_brief(cfg: dict) -> str:
    """The report's standing brief for triage - why it exists and what would count as off
    (classify_intent's `watch`): `watch_for`, or the sentence a card saved with the old work line carries."""
    old = (cfg.get('route') or {}).get('work') or {}
    return str(cfg.get('watch_for') or '').strip() or (str(old.get('when') or '').strip() if old.get('how') == 'ai' else '')


def from_old_rules(cfg: dict) -> dict:
    """A report saved before the card, written down as the card - meaning exactly what it did.

    `reach` (always | wrong | rule, absent = a condition means rule, the Assistant means wrong, else
    always) set the Timeline and the alert alike; the deliver block had its own copy of the same three
    words; `triage` switched work on for a run that spoke. `wrong` read a VERDICT line the model was
    told to write - the judge reads the run itself now, against the same sentence.
    """
    if (r := cfg.get('route')) and any(str((r.get(l) or {}).get('how') or '').strip().lower() in ROUTE for l in (*LINES, 'work')):
        # the old work line's sentence is the triage brief now, so it moves to watch_for rather than drop
        brief = work_brief(cfg)
        # ...and the old work line WAS the triage line ("is this run work?"), so a card that still carries one keeps its meaning
        route = {**full_route(cfg), **({'triage': dict(w)} if 'triage' not in r and _set_line(w := r.get('work')) else {})}
        return {**{k: v for k, v in cfg.items() if k not in ('reach', 'triage')}, 'route': route, **({'watch_for': brief} if brief else {})}
    a, d = dict(cfg.get('alert') or {}), dict(cfg.get('deliver') or {})
    def line(how, cond):
        if how == 'always': return {'how': 'always'}
        if how == 'rule':
            w = str(cond.get('when') or '').strip().lower()
            if w == 'failed': return {'how': 'never'}        # a failure reaches the owner in the app, and only there
            if w not in ALERT_WHEN: return {'how': 'always'}
            return {'how': 'rule', 'rule': w, **({'count': cond['count']} if cond.get('count') not in (None, '') else {}),
                    **({'text': cond['text']} if cond.get('text') else {})}
        return {'how': 'ai', 'when': 'something in it is wrong, or needs me'}
    reach = str(cfg.get('reach') or '').strip().lower()
    old_default = cfg.get('type') == 'assistant' and reach not in ('always', 'wrong', 'rule') and not str(a.get('when') or '').strip()
    if reach not in ('always', 'wrong', 'rule'):
        reach = 'rule' if str(a.get('when') or '').strip() else 'wrong' if cfg.get('type') == 'assistant' else 'always'
    send = str(d.get('send') or '').strip().lower()
    route = {'timeline': line(reach, a), 'alert': line(reach, a) if a.get('to') else {'how': 'never'},
             'send': line(send if send in ('always', 'wrong', 'rule') else 'always', d)}
    # the Assistant's default route was a judge over its own voice
    if old_default: route['timeline'] = default_route(cfg)['timeline']
    out = {k: v for k, v in cfg.items() if k not in ('reach', 'triage')}
    if a: out['alert'] = {k: v for k, v in a.items() if k not in ('when', 'count', 'text')}
    if d: out['deliver'] = {k: v for k, v in d.items() if k not in ('send', 'when', 'count', 'text')}
    return {**out, 'route': route}


def _set_line(r) -> bool: return str((r or {}).get('how') or '').strip().lower() in ROUTE


def triage_from(cfg: dict) -> dict:
    """The triage line a report saved before the line existed gets, read off how it already behaves (store's one-time migration).
    A Reports line that speaks only on a condition is a MONITOR - it talks when something is wrong - so triage takes that same
    condition; one that posts every run (a digest, a daily summary) is news, and news is never triaged (the owner, 2026-10-16).
    An old work line is the triage line by another name. An assistant voice keeps triaging what it says, as it always has (its
    ideas are judged one by one, assistant.triage_ideas): only a rule carries over, since a rule asks nothing of a model."""
    r = cfg.get('route') or {}
    if _set_line(r.get('work')): return dict(r['work'])
    how = route_of(cfg, 'timeline')[0]
    if cfg.get('type') == 'assistant': return dict(r['timeline']) if how == 'rule' else {'how': 'always'}
    return dict(r.get('timeline') or default_route(cfg)['timeline']) if how in ('ai', 'rule') else {'how': 'never'}


def as_card(cfg: dict) -> dict:
    """A report as it is SAVED: written in the old words (reach, triage, an alert condition, a send rule)
    it is converted as it always meant; with no route at all it gets the card a new report shows -
    every line at its default. The startup migration converts rows saved before the card existed."""
    old = any(k in cfg for k in ('reach', 'triage')) or any(str((cfg.get(b) or {}).get(k) or '').strip()
                                                           for b, k in (('alert', 'when'), ('deliver', 'send')))
    return from_old_rules(cfg) if old or cfg.get('route') else {**cfg, 'route': full_route(cfg)}


# ── a source that cannot be read ──────────────────────────────────────────────────────────────
# The owner, 2026-10-21: "reports should skip their run if the data source doesn't work and it will show up in error of
# course. If one source works and one doesn't it should have a note on the report run of course." A fresh install with no
# mailbox posted "One more and you're clear." over mail that did not exist. Nothing to read is a FAILED run with the
# reason (the bell's, like any failed run); some of it unreadable is a run over the rest, the rest named on it (`note`).
class Said(ValueError):
    """WHAT A SYSTEM SAID TO A CALL IT DID NOT RUN, IN ITS OWN WORDS - the one error an executor's failure reaches an agent as (the walk,
    2026-12-07: a query the database refused was answered "run_system failed inside Taskuary ... your call was not at fault ... do not call
    it again"; the agent made its query right and it ran). Whose fault a system's no is, no door can know: it is told what the system said,
    with the way on."""
    def __init__(self, t: str, e: Exception, where: str = ''):
        from .agenttools import call_of, refusal
        from .failures import unreached
        # ...one never reached said nothing, and the same call again cannot reach it either (17 of them, 2026-12-24 on: a VPN that was off, answered
        # with the driver's dump and a sample query for the same dead server)
        if unreached(e):
            return super().__init__(refusal(f"{t} was never reached, so nothing was run: {where or 'its server'} did not answer this computer - it is down, or this "
                                            "computer is off its network (a VPN that is off, for one)", 'go on without it and tell the owner it could not be reached'))
        from .connectorops import by_site
        from .docsync import system_call
        # ...with the call its manual shows (the replay, 2026-12-09: refused three times in one turn on the words "call it again made right" alone)
        super().__init__(refusal(f"{t} did not run it. It said: {' '.join(str(e).split()) or type(e).__name__}",
                                 "where its words name what is wrong with the call, call it again made right - its manual's "
                                 f"{call_of('run_system', system_call(t))} - else {by_site(card_of(t)) or 'go on without it and tell the owner what it said'}"))
def ran(t: str, cfg: dict):
    "Executor `t` run on `cfg`: what it gave - and what it raised that is no refusal of Taskuary's own, as what the system said (Said)."
    try: return REGISTRY[t](cfg)
    except (KeyError, ValueError, TypeError, PermissionError, LookupError): raise
    except Exception as e:
        if getattr(e, 'detail', None) is not None: raise
        raise Said(t, e, str(cfg.get('server') or cfg.get('host') or '')) from e


class Skipped(RuntimeError):
    """No source this run reads could be read. The message is the whole reason, said to the owner as it is."""


class NothingToReport(Skipped):
    """Nothing is connected and there is nothing of Taskuary's own to report on either. Not a failure (the owner,
    2026-10-21): the run is kept in the history with this reason, but it is not failed, posts nothing and rings no bell."""


def source_title(t: str) -> str:
    from .connectorcatalog import by_type
    return (by_type(card_of(t)) or {}).get('title') or str(t or 'the source')


def plain_reason(e) -> str:
    from .say import plain_failure
    return plain_failure(e if isinstance(e, Exception) else RuntimeError(str(e)))[:300]


def unread_note(notes) -> str:
    """The run's note for the sources it went on without - what the run history and the bell show beside a run that worked."""
    return 'Not read this run: ' + '; '.join(f'{l} - {w}' for l, w in notes) if notes else ''


def run_failed(subject: str) -> bool:
    """Did this run fail? The one test (reports, the rail and the run history all ask it). The
    headline after the title says FAILED, or EVERY one of several sources says `label: FAILED`. One
    source of three failing is a run that worked without it (D7, the owner 2026-09-28): the good
    sources' results are kept and sent, and the failed one is named (failed_sources) in the bell."""
    # the LAST dash: a title may carry one of its own ("AP — daily — FAILED" read as a success, R1)
    head = str(subject or '').rsplit('—', 1)[-1].strip()
    return head == 'FAILED' or all(p.strip().endswith(': FAILED') for p in head.split('·'))


def failed_sources(subject: str) -> list:
    """The labels of the sources that failed in a run that otherwise worked."""
    head = str(subject or '').rsplit('—', 1)[-1]
    return [p.strip()[:-len(': FAILED')] for p in head.split('·') if p.strip().endswith(': FAILED')]


def read_result(head: str, body: str, failed: bool = False, found: int = None) -> dict:
    """What this run found, read ONCE, for every line. `found` is the count when the source knows it
    itself (the Assistant's own lines) rather than something to read off the text."""
    return {'head': str(head or ''), 'body': str(body or ''), 'failed': bool(failed),
            'n': found if found is not None else result_count(head, body)}


# The one rule that keeps a judge honest, said ONCE for both roads (chat judge and decision model).
EVIDENCE_RULE = shipped.prompt('reports-evidence')

JUDGE_SYSTEM = shipped.prompt('reports-judge', evidence_rule=EVIDENCE_RULE)


def judge_prompt(cfg: dict) -> str:
    """The questions this report's judge is asked - the same text the card shows under `see the prompt`."""
    return '\n'.join(f'{l.upper()}: yes|no — {LINE_SAYS[l]}, but only if: {w}'
                     for l in LINES for h, w in [route_of(cfg, l)] if h == 'ai')


_FLAG = re.compile(r'^[ \t>*_\-]*(TIMELINE|ALERT|SEND|TRIAGE)\s*:\s*(yes|no)\b[ \t:.\-—]*(.*)$', re.I | re.M)


def judge_state(res: dict) -> str:
    """What a judge reads: the run's conclusion, not the rows under it. When a report has an ai_prompt
    its body is the summary, then RAW_MARK, then the rows; the summariser read those rows already, with
    the prompt's knowledge the judge does not have ("these two sites were divested, their 403 is
    expected"), so a judge shown the rows re-litigates a better-informed decision. A report with no
    prompt has no marker, and its rows ARE its conclusion."""
    body = str(res.get('body') or '')
    if (cut := body.find(RAW_MARK)) != -1: body = body[:cut]
    return f"{res['head']}\n\n{body}".strip()[:AI_CHARS]


def chat_judge(llm, learned: str = ''):
    """An ordinary brain, wearing the judge's contract: `judge(state, ask, cfg) -> {line: bool}`,
    or None for "this judge did not answer"."""
    @aiusage.named('reports.judge')
    def judge(state: str, ask: list, cfg: dict):
        try: out = llm(JUDGE_SYSTEM + judge_prompt(cfg) + memory_rule(learned), f'What the run came back with:\n\n{state}',
                       max_tokens=JUDGE_TOKENS) or ''
        except Exception as e:
            logger.warning(f'the routing judge failed, so the run reaches the owner: {e}')
            return None
        said = {m.group(1).lower(): m.group(2).lower() == 'yes' for m in _FLAG.finditer(out)}
        if any(l not in said for l in ask):
            logger.warning(f'the routing judge answered {sorted(said) or "nothing"} of {sorted(ask)}')
            return None
        return {l: said[l] for l in ask}
    return judge


def decide(cfg: dict, res: dict, llm=None, judge=None, learned: str = '') -> dict:
    """Where this run goes: one bool per line and the sentence that says why.

    `llm` writes prose and `judge` answers booleans; they are passed apart so this never guesses.
    A line the judge did not answer - or a judge that would not run - REACHES the owner: a monitor
    that silently stops speaking is worse than one that speaks too often.

    A FAILED run reaches the owner in the app and nowhere else (the owner, 2026-09-27: "it's okay if
    it errors out only in the app"), and only in the bell (2026-09-28): no row, never a task, never a
    ping, never a "Report error" sent to the people a report is addressed to.
    """
    if res['failed']: return {**{l: False for l in LINES}, 'why': 'the report failed to run'}
    how = {l: route_of(cfg, l) for l in LINES}
    ask = [l for l in LINES if how[l][0] == 'ai']
    said = {}
    if ask:
        said = judge(judge_state(res), ask, cfg) if judge is not None else chat_judge(llm, learned)(judge_state(res), ask, cfg) if llm else None
        # ...a line the judge did not answer reaches the owner - but triage, which makes work, is not run on no answer (decided 2026-11-12)
        if said is None: said = {l: l != 'triage' for l in ask}
    rule = lambda l: bool(condition_fires(**{k: v for k, v in ((cfg.get('route') or {}).get(l) or {}).items() if k in ('rule', 'count', 'text')}, res=res))
    out = {l: rule(l) if h == 'rule' else said.get(l, h == 'always') for l, (h, _) in how.items()}
    # the one reason anybody reads is the alert's: it quotes the owner's own rule, never a paraphrase
    return dict(out, why=f'your rule: {how["alert"][1]}' if how['alert'][1] else '')


def result_count(head: str, body: str) -> int:
    """How many things the report found. Row executors say it in the headline ("0 rows",
    "12 rows (capped...)", a leading total for money); anything else is counted by non-blank lines."""
    m = _LEADING_COUNT.match(str(head or ''))
    if m: return int(m.group(1).replace(',', ''))
    return len([ln for ln in str(body or '').splitlines() if ln.strip()])


def condition_fires(rule=None, count=None, text=None, res: dict = None) -> str:
    """Does this result trip that rule, and in what words? '' means it does not."""
    when = str(rule or '').strip().lower()
    if not when: return ''
    if when not in ALERT_WHEN: raise ValueError(f'unknown rule {when!r} - one of {", ".join(ALERT_WHEN)}')
    n, text, hay = res['n'], str(text or ''), f"{res['head']}\n{res['body']}".lower()
    want = float(count or 0)
    return {'nothing_came_back': 'nothing came back' if n == 0 else '',
            'something_came_back': f'{n} came back' if n > 0 else '',
            'fewer_than': f'only {n} came back, expected at least {want:g}' if n < want else '',
            'more_than': f'{n} came back, more than the {want:g} expected' if n > want else '',
            'contains': f'the result mentions "{text}"' if text and text.lower() in hay else '',
            'missing': f'the result never mentions "{text}"' if text and text.lower() not in hay else ''}[when]


def _echoes(head, title) -> bool:
    """Is this headline just the report's own name back again?

    "Assistant for Backend Monitoring - 1 line(s)" is, and printing it under a line that already
    said the name is what made an alert read like a machine talking to itself.
    """
    h, t = str(head or '').strip().lower(), str(title or '').strip().lower()
    return not h or not t or h.startswith(t)


def send_alert(store, src: dict, cfg: dict, why: str, head: str, body: str) -> dict:
    """Put the alert on the owner's phone (or wherever they chose), and on the timeline.

    Unlike `deliver`, this does NOT default to the review gate. The review gate exists so
    Taskuary never writes to OTHER PEOPLE unasked; an alert is the owner telling themselves
    something is wrong, and one that waits in a queue for approval is not an alert. The channel
    still has to be switched on under Settings → Replies, so "Taskuary may write to WhatsApp"
    remains one decision the owner made once.
    """
    a = cfg.get('alert') or {}
    to = a['to'] if isinstance(a.get('to'), list) else [x.strip() for x in str(a.get('to') or '').split(',') if x.strip()]
    title = cfg.get('title') or src['Address']
    # AN INBOX IS NOT A DESTINATION, checked at the door rather than only in the picker. A report
    # addressed before the picker knew better still holds the old chat, and goes on posting into it
    # every run - #140 "Assistant for Backend Monitoring" was alerting into the WhatsApp group it
    # reads (the owner, 2026-09-17: "it should never send to input channels"). Delivery is not
    # guarded here: it waits on the task, so a person chose to send that one.
    from . import outbound, remote_assistant
    refuse = outbound.refuse_input_chat(store, a.get('channel') or 'whatsapp', to)
    if refuse: raise RuntimeError(f'the alert was not sent: {refuse}. Point it at your own chat under Reports.')
    # THE OWNER'S OWN CHAT HEARS AN ALERT ONLY WHILE THEY ARE TALKING THERE - or, urgent being what an alert is, when they allowed
    # urgent items to text them (remote_assistant.may_hear, 2026-10-24). Held, the run is still on Reports; nothing failed.
    ch = a.get('channel') or 'whatsapp'
    if to and not (to := remote_assistant.may_hear(store, ch, to, f'the alert of {title}', urgent=True)):
        store.audit('source', src['SourceId'], 'alert_held', 'report', 'agent', {'channel': ch, 'why': why})
        return {'held': True, 'why': why}
    subj = (a.get('subject') or f'{title} — {why}').strip()
    note = str(a.get('note') or '').strip()
    # THE TITLE ONCE. It led with "<title>: <why>." and then carried the headline, which for an
    # Assistant check is "<title> - 1 line(s)" - so the report's name arrived twice, with a plural
    # nobody writes (the owner, 2026-09-17: "it looks terrible"). What is worth reading on a phone
    # is the name, what is wrong, and the finding itself.
    lead = f'{title}: {why}' if why else str(title)
    if not lead.endswith(('.', '!', '?', ':')): lead += '.'
    text = '\n\n'.join(x for x in [lead, note, '' if _echoes(head, title) else str(head or '').strip(),
                                      str(body or '').strip()[:1500]] if x)
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    mid = store.add_message({
        'ExternalId': f'alert:{src["SourceId"]}:{stamp}', 'ConversationId': f'report:{src["SourceId"]}',
        'Channel': ch, 'SourceName': title, 'Subject': subj, 'FromName': 'Taskuary', 'SentAt': stamp,
        'BodyText': text, 'Direction': 'out', 'Status': 'draft'})
    sent = _sent_out(store, mid, ch, to, subj, text, 'the alert')
    store.add_route(mid, None, 'send', None, f'alert - {why}; sent to {", ".join(to) or "nobody"} on {ch}', [], 'report')
    store.audit('message', mid, 'alert_sent', 'report', 'agent', {'to': to, 'channel': ch, 'why': why})
    return {'message_id': mid, 'why': why, 'sent': sent}


def expire_previous_runs(store, src: dict, cfg: dict, mid: int) -> list:
    """A report supersedes itself. By the time tonight's "Process Error Check - 0 rows" has run,
    last night's is not news, and seven of them stacked up in the reports band say nothing that the
    newest one does not (the owner, 2026-09-16: "by the time the next one runs we don't need past
    one"). The same is true of the morning digest: yesterday's brief is not this morning's.

    NOTHING IS DELETED. The earlier run is settled `done` - off the work rail, still on the Timeline
    with its rows and its chart - which is exactly what pressing Done on it would have done.

    The one that is kept is the one that became WORK. A run triage turned into a task, or that the
    owner promoted, is not a stale copy of the newest run: it is a job with something still owed on
    it, and a job does not expire because a schedule fired. Off switches it per report.
    """
    if not cfg.get('expire', True): return []
    from . import funnel
    cid = f'report:{src["SourceId"]}'
    retired = []
    # ONE wake-up for the batch. Every settle empties the pile cache and fires the live event each
    # open Assistant answers with a forced rebuild - and the first run after this ships has a
    # hundred and fifty backlogged runs to retire, which would be a hundred and fifty rebuilds of a
    # sixty-item pile racing each other.
    with store.one_poke():
        for r in store.report_runs_before(cid, mid):
            tid = r.get('TaskId')
            if tid and (store.get_task(tid) or {}).get('Status') not in ('done', 'dropped'): continue
            key = f"report:{r['MessageId']}"
            try: funnel.settle(store, key, 'done', 'report')
            except Exception as e: logger.debug(f'reports: could not retire {key} - {e}')
            else: retired.append(r['MessageId'])
    if retired: logger.info(f"reports: {cfg.get('title') or src['Address']} superseded {len(retired)} earlier run(s)")
    return retired
def superseded(store, mids) -> set:
    """The runs among `mids` a newer run of their report retired (expire_previous_runs, settled by the report itself): off the rail, and
    what search finds is the run that stands (the whole-app walk, 2026-12-02: a dashboard's old numbers in search, its new ones on the rail)."""
    keys = [f'report:{m}' for m in mids]
    if not keys: return set()
    return {int(r['Key'][7:]) for r in store._rows(f"SELECT Key FROM funnel_state WHERE By='report' AND Status='done' AND Key IN ({','.join('?' * len(keys))})", keys)}


def _deliver(store, src: dict, cfg: dict, title: str, subject: str, body: str, mid=None) -> str | None:
    """Send it, and say what went wrong if it did not. Returns the error for the run history."""
    try:
        deliver_report(store, src, cfg, subject, body)
        send_failed(store, src, 'send')
        return None
    except Exception as e:
        logger.warning(f'outbound delivery for {title} failed: {e}')
        to = (cfg.get('deliver') or {}).get('to')
        send_failed(store, src, 'send', f"it could not be sent to {', '.join(to) if isinstance(to, list) else to or 'nobody'}", e)
        if mid is not None:
            store.add_route(mid, None, 'feed', None, f'the report ran; sending it out failed: {str(e)[:200]}',
                            [], 'report')
        return str(e)[:600]


def alert_or_file(store, src: dict, cfg: dict, why: str, head: str, body: str) -> str | None:
    """Send the alert; if it cannot go, the bell says so. Returns the error, or None when it went.

    A refused alert used to be a log line and nothing else: #140's went to a WhatsApp group Taskuary also
    reads, the door refused every one for a week (the owner's own rule, 2026-09-17: never send into an input
    chat), and the owner simply "was not getting those messages" (2026-09-24)."""
    title = cfg.get('title') or src['Address']
    try:
        send_alert(store, src, cfg, why, head, body)
        send_failed(store, src, 'alert')
        return None
    except Exception as e:
        logger.warning(f'alert for {title} failed: {e}')
        a = cfg.get('alert') or {}
        to = a.get('to'); who = ', '.join(to) if isinstance(to, list) else str(to or 'nobody')
        send_failed(store, src, 'alert', f"it found something ({why}) but the alert to {who} on {a.get('channel') or 'whatsapp'} was not sent", e)
        return str(e)[:600]


SEND_FAILED = 'report_send_failed:'     # + '<kind>:<SourceId>' -> what the bell says, until the next one goes


def send_failed(store, src: dict, kind: str, what: str = '', err=None) -> None:
    """A send or an alert that did not go is the BELL'S (the owner, 2026-09-28: "remove to notification"),
    never a row on the rail. One per report and kind, the latest; the next one that goes clears it."""
    key = f"{SEND_FAILED}{kind}:{src['SourceId']}"
    if err is None:
        if store.get_setting(key): store.set_setting(key, '', 'report')
        return
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    store.set_setting(key, json.dumps({'what': what, 'error': str(err)[:500], 'at': stamp}), 'report')
    store.audit('source', src['SourceId'], f'report_{kind}_failed', 'report', 'agent', {'error': str(err)[:200]})


# A REPORT HE SET UP SENDS ON ITS OWN (the owner, 2026-11-17: "approval is only for emails/chats etc where the input is from the outside,
# internal generated reports sent out do not require approval"). Review stays his to choose for any one report.
GATE = 'auto'


def deliver_report(store, src: dict, cfg: dict, subject: str, body: str) -> dict:
    """A report that goes OUT: to an address the owner chose, on a channel they picked, either
    after they have read it or straight away.

    `gate` defaults to GATE ('auto'): the report is his own work, set up by him, so it goes on its schedule - approval is for what
    answers input from outside. 'review' holds each run as a draft on its task for him to read first.

    Either way it lands on the timeline as an outbound row, so the funnel shows both directions.
    """
    d = cfg.get('deliver') or {}
    gate = str(d.get('gate') or GATE).strip().lower()
    if gate not in ('review', 'auto'):
        raise ValueError("invalid report delivery gate: choose 'review' or 'auto'")
    to = d.get('to') if isinstance(d.get('to'), list) else [x.strip() for x in str(d.get('to') or '').split(',') if x.strip()]
    subj = (d.get('subject') or subject or cfg.get('title') or 'Report').strip()
    # a report sent to the owner's own chat BY ITSELF is a push nobody asked for: held outside a conversation there, the run still on
    # Reports (remote_assistant.may_hear, 2026-10-24). A reviewed one goes when the owner presses its yes - that is them asking.
    if gate == 'auto' and to:
        from . import remote_assistant
        if not (to := remote_assistant.may_hear(store, d.get('channel') or 'email', to, cfg.get('title') or 'a report')):
            store.audit('source', src['SourceId'], 'delivery_held', 'report', 'agent', {'channel': d.get('channel')})
            return {'gate': 'auto', 'held': True}
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    mid = store.add_message({
        'ExternalId': f'out:{src["SourceId"]}:{stamp}', 'ConversationId': f'report:{src["SourceId"]}',
        'Channel': d.get('channel') or 'email', 'SourceName': cfg.get('title') or src['Address'],
        'Subject': subj, 'FromName': 'Taskuary', 'SentAt': stamp, 'BodyText': body,
        'Direction': 'out', 'Status': 'draft'})
    who = ', '.join(to) or 'nobody yet'
    if gate == 'review':
        store.add_review({'MessageId': mid, 'Kind': 'outbound', 'Status': 'pending', 'DraftText': body,
                          'Reason': f'{cfg.get("title") or "report"} → {who}. Approve to send it.',
                          '_task_title': f'Report · {cfg.get("title") or "report"} → {who}',
                          'Deliver': json.dumps({'channel': d.get('channel') or 'email', 'to': to, 'subject': subj})})
        store.add_route(mid, None, 'draft', None,
                        f'outbound report waiting for you - approve on the task and it goes to {who}', [], 'report')
        store.audit('message', mid, 'outbound_drafted', 'report', 'agent', {'to': to, 'channel': d.get('channel')})
        return {'gate': 'review', 'message_id': mid, 'to': to}
    sent = _sent_out(store, mid, d.get('channel') or 'email', to, subj, body, 'the report')
    store.add_route(mid, None, 'send', None,
                    f'sent automatically to {who} - this report is set to send without review', [], 'report')
    store.audit('message', mid, 'outbound_sent', 'report', 'agent', {'to': to, 'channel': sent.get('channel')})
    return {'gate': 'auto', 'message_id': mid, 'sent': sent}


def _sent_out(store, mid: int, ch: str, to, subj: str, body: str, what: str) -> dict:
    "Send the outbound line `mid` keeps as a draft; it reads sent only on the provider's receipt - a refused send leaves no 'sent' row."
    from . import outbound
    sent = outbound.send_out(store, ch, to, subj, body)
    if not isinstance(sent, dict) or not sent.get('channel'): raise outbound.UncertainDelivery(f'the provider returned no delivery receipt for {what}')
    store.set_message_status(mid, 'sent')
    return sent


def _own_data(src: dict) -> bool:
    """Does this report read nothing but the store? An unknown type counts as dialling out, which
    is the conservative half of the split - it waits behind the local ones rather than ahead."""
    try: return (json.loads(src.get('ConfigJson') or '{}').get('type') or 'rest') in STORE_BACKED
    except ValueError: return False


# ── one road for running a report ──────────────────────────────────────────────────────────
# The clock, the app start, Run due now, Run now, the Assistant and the phone all run a report HERE,
# and nowhere else (the owner, 2026-09-27). They used to be six doors taking different parts of the
# job - one held a lock, one did not; one used up the daily cap, one did not; one answered the chat -
# so the same report could run twice at once, and Run now at 10:00 cancelled the 18:00 checkup.
_RUNNING, _RUNNING_LOCK = set(), threading.Lock()


def run_one(store, src: dict, llm=None, trigger: str = 'schedule') -> dict:
    """Run one report now. One run of a report at a time - a second door asking while it runs is
    told so, not queued behind it.

    ONLY A SCHEDULED RUN MOVES THE CLOCK (LastPolledAt). A manual run is extra: it does not use up
    "once a day" or push the next slot back (C4). A failed scheduled run moves it too - it is tried
    again at its next slot, never in between (the owner, 2026-09-28: every 15 minutes for ever paid
    for the AI each time), and the failure is told to the owner instead."""
    sid = src['SourceId']
    with _RUNNING_LOCK:
        if sid in _RUNNING: return {'busy': True, 'subject': f"{src.get('Address')} is already running"}
        _RUNNING.add(sid)
    try: return run_report_source(store, src, llm, trigger)
    finally:
        if trigger == 'schedule': store.touch_source(sid)
        with _RUNNING_LOCK: _RUNNING.discard(sid)


def due_reports(store, startup: bool = False) -> list:
    """The reports owed a run now. One report whose settings do not parse is skipped - it never stops
    the others (it used to raise out of this list and silence every report and the morning line)."""
    out = []
    for s in store.list_sources():
        if s['Channel'] != 'report': continue
        try: cfg = json.loads(s.get('ConfigJson') or '{}')
        except ValueError:
            logger.warning(f"report {s.get('Address')} has settings that do not parse - skipped"); continue
        if is_due(cfg, s.get('LastPolledAt'), startup): out.append(s)
    return out


def _is_advisor(src: dict) -> bool:
    try: return json.loads(src.get('ConfigJson') or '{}').get('type') == 'assistant'
    except (ValueError, AttributeError): return False


def run_due_reports(store, startup: bool = False) -> int:
    """Every due report, own-data ones FIRST and each one walled off from the others.

    On a startup catch-up these run one after another, so a source that is merely unreachable used
    to hold up everything behind it: a SQL Server that was not there spent 41 s in an ODBC login
    timeout, and the owner's Morning digest and Assistant post - which read nothing but Taskuary's
    own database - waited it out (the owner, 2026-09-04: the first item took ~3 minutes). Ordering
    the local ones first means what they actually read lands while the dial-out ones take their time.

    And one report may not cost the others their run. A failing executor files a FAILED row and
    returns, but a runner that RAISES used to abort the whole loop, silently skipping every report
    after it and leaving them un-touched so the next poll started over.
    """
    from .llm import build_llm
    try: llm = build_llm(store, job='report')
    except Exception: llm = None
    # THE ADVISOR ON ITS CLOCK IS THE ADVISOR (2026-10-26): handed this report brain, the scheduled pass ran as job='report' while
    # the same pass run with no brain asks for job='advisor' (assistant._run) - one Advisor, two routes, and Auto's rules for the
    # Advisor never reached the run that posts to the rail. A report that names its own brain still gets it (report_llm).
    adv = []
    def advisor():
        if not adv:
            try: adv.append(build_llm(store, job='advisor'))
            except Exception: adv.append(llm)
        return adv[0]
    n = 0
    for src in sorted(due_reports(store, startup), key=lambda s: not _own_data(s)):
        # a runner that RAISES is a failed run in the history (run_report_source keeps it), run again at
        # its next slot - never a reason to skip the reports behind it
        try: n += not run_one(store, src, advisor() if _is_advisor(src) else llm).get('busy')
        except Exception as e: logger.warning(f"report {src.get('Address')} raised, skipping it and running the rest - {e}")
    return n
