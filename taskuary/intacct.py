"""Sage Intacct: the XML gateway, as a read connection.

Ported from a working client the owner already had. What came across is the PROTOCOL -
session login, readByQuery with paging, and the object lookup - not the twenty-six per-object
wrapper classes, whose whole content was a hardcoded field list each. Those lists are the thing
that goes stale when Intacct adds a field, and `lookup` already asks the server for the real
one, so a report names the object and the fields it wants and the wrapper layer disappears.

Two calls carry everything:
  query(cfg, object, fields, filters, limit)  -> [ {FIELD: value}, ... ]
  fields_of(cfg, object)                      -> [ {'ID', 'DESCRIPTION', 'DATATYPE'}, ... ]

fields_of is not a convenience. Nobody remembers that a GL entry's amount is AMOUNT but a bill's
is TOTALENTERED, and the composer (see compose.py) hands the field list to the model so a report
written in English is built against the schema this company actually has, custom fields included,
instead of a plausible guess.

Auth is FIVE credentials, which is unusual enough to be worth naming: a sender id and password
identify the integration (issued by Sage to whoever wrote the client), a user id and password
identify the person, and a company id picks the tenant. The first pair is not a second factor on
the second - they authorise different things, and the web login's password is NOT the API user's.
"""
import json, re, time
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import requests
from loguru import logger

GATEWAY = 'https://api.intacct.com/ia/xml/xmlgw.phtml'
PAGE = 1000                  # Intacct's own cap is 2000; smaller pages fail sooner and pause less
TIMEOUT = 60                 # a wide readByQuery over a year of GL is genuinely slow
SESSION_TTL = 1500           # Sage expires an API session well before an hour; renew at 25 min
CREDS = ('sender_id', 'sender_password', 'user_id', 'user_password', 'company_id')

# '=' is what a person writes; these are what the gateway calls them.
OPS = {'=': 'equalto', '!=': 'notequalto', '>': 'greaterthan', '<': 'lessthan',
       '>=': 'greaterthanorequalto', '<=': 'lessthanorequalto',
       'like': 'like', 'notlike': 'notlike', 'in': 'in', 'notin': 'notin', 'isnull': 'isnull', 'isnotnull': 'isnotnull'}

_sessions = {}               # company_id -> (session_id, endpoint, when)


class IntacctError(RuntimeError): pass


def _el(parent, tag, text=None, **attrs):
    e = ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})
    if text is not None: e.text = str(text)
    return e


def _control(root, cfg, controlid='taskuary', unique=False):
    c = _el(root, 'control')
    _el(c, 'senderid', cfg['sender_id']); _el(c, 'password', cfg['sender_password'])
    # uniqueid=true makes the gateway refuse a controlid it has already seen - the idempotency a
    # WRITE needs when a timeout lands after the server committed (create); reads keep it off
    _el(c, 'controlid', controlid); _el(c, 'uniqueid', 'true' if unique else 'false')
    _el(c, 'dtdversion', '3.0'); _el(c, 'includewhitespace', 'false')
    return c


def _post(url, doc):
    """The endpoint comes back from Sage's own login response, so it is not the owner's URL and
    is not a URL an agent chose either - it is pinned to intacct.com rather than trusted. A
    login that answers with somewhere else is a bug or an attack, and neither should be posted
    credentials."""
    host = (urlparse(url).hostname or '').lower()
    if not (host == 'intacct.com' or host.endswith('.intacct.com')):
        raise IntacctError(f'refusing to post credentials to {host or url} - not a Sage Intacct endpoint')
    body = ET.tostring(doc, encoding='utf-8', xml_declaration=True)
    r = requests.post(url, data=body, headers={'Content-Type': 'application/xml'}, timeout=TIMEOUT)
    r.raise_for_status()
    return ET.fromstring(r.content)


def _check(res):
    """Intacct answers 200 with <status>failure</status>, so the HTTP code says nothing. The
    error text is in description2 and is usually the only clue about what the API user cannot
    see, which makes it worth carrying to the owner verbatim rather than reducing to 'failed'."""
    if 'failure' not in [s.text for s in res.iter('status')]: return
    msgs = [d.text for d in res.iter('description2') if d.text] or \
           [d.text for d in res.iter('description') if d.text]
    # ...an <error> with neither still names its number, and often how to put it right: thrown away, an agent had nothing to correct and asked again blind (2027-01-01)
    if not msgs: msgs = [' - '.join(filter(None, (e.findtext('errorno'), e.findtext('correction')))) for e in res.iter('error')]
    raise IntacctError('; '.join(filter(None, msgs))[:500] or 'Intacct refused this call and gave no reason')


def _missing(cfg): return [k for k in CREDS if not str(cfg.get(k) or '').strip()]


def login(cfg, force=False):
    """(session_id, endpoint), cached per company. Every call after this one rides the session,
    which is the difference between one login and one login per report row."""
    if miss := _missing(cfg):
        raise IntacctError('the Intacct connection is missing ' + ', '.join(miss).replace('_', ' '))
    key = cfg['company_id']
    hit = _sessions.get(key)
    if hit and not force and time.time() - hit[2] < SESSION_TTL: return hit[0], hit[1]

    root = ET.Element('request'); _control(root, cfg)
    op = _el(root, 'operation')
    login_el = _el(_el(op, 'authentication'), 'login')
    _el(login_el, 'userid', cfg['user_id']); _el(login_el, 'companyid', cfg['company_id'])
    _el(login_el, 'password', cfg['user_password'])
    if ent := str(cfg.get('entity_id') or '').strip(): _el(login_el, 'locationid', ent)
    _el(_el(_el(op, 'content'), 'function', controlid='login'), 'getAPISession')

    res = _post(cfg.get('gateway') or GATEWAY, root)
    _check(res)
    sid = res.findtext('.//sessionid')
    end = res.findtext('.//endpoint') or (cfg.get('gateway') or GATEWAY)
    if not sid: raise IntacctError('Intacct accepted the login but returned no session id')
    _sessions[key] = (sid, end, time.time())
    logger.info(f"intacct: session open for company {cfg['company_id']}")
    return sid, end


def _envelope(cfg, sid, controlid='taskuary', unique=False):
    root = ET.Element('request'); _control(root, cfg, controlid, unique)
    op = _el(root, 'operation')
    _el(_el(op, 'authentication'), 'sessionid', sid)
    return root, _el(_el(op, 'content'), 'function', controlid='q')


def _send(cfg, fill, controlid='taskuary', unique=False):
    """ONE call on the session: `fill` writes the function, and the checked answer comes back. A session Sage no longer holds (its own
    timeout, a sign-in elsewhere - well inside SESSION_TTL) fails the operation's AUTHENTICATION: that one is replaced once and the call
    made again, under the same controlid, so a write it never took is not refused as a repeat and one it took is not booked twice."""
    for fresh in (False, True):
        sid, end = login(cfg, force=fresh)
        root, fn = _envelope(cfg, sid, controlid, unique)
        fill(fn)
        res = _post(end, root)
        if not fresh and any(a.findtext('status') == 'failure' for a in res.iter('authentication')): continue
        _check(res)
        return res


def _filter_xml(parent, filters):
    """filters = [[FIELD, op, value], ...], ANDed. One condition needs no <and> wrapper and
    Intacct rejects the empty one, so the single case is spelled separately."""
    if not filters: return
    fil = _el(parent, 'filter')
    tgt = _el(fil, 'and') if len(filters) > 1 else fil
    for f in filters:
        field, op, val = (list(f) + [None])[:3]
        name = OPS.get(str(op).strip().lower().replace(' ', ''))          # ...`not like`, as SQL says it
        if not name: raise IntacctError(f'unknown filter operator {op!r} - use one of {", ".join(OPS)}')
        cond = _el(tgt, name)
        _el(cond, 'field', field)
        if name in ('in', 'notin'):
            # ...a list in words or JSON is that list: "V1, V2" sent as one value matched nothing, an empty answer read as "none"
            vals = val if isinstance(val, (list, tuple)) else _listed(val, 'values') if isinstance(val, str) and (',' in val or val.strip().startswith('[')) else [val]
            for v in vals: _el(cond, 'value', v)
        elif name not in ('isnull', 'isnotnull'):
            _el(cond, 'value', val)


def _rows(res, tag='data'):
    data = next(res.iter(tag), None)
    return [{c.tag: (c.text or '') for c in rec} for rec in list(data or [])]


# AN AGENT'S SHAPES, TAKEN AS MEANT (the live task, 2026-11-17): `fields` came as "A, B" and as '["A", "B"]' and was read a letter at a time;
# a list in words or JSON is that list. A filter in words is not guessed at: the error shows the shape, and nothing is sent
FILTER_SHAPE = 'filters is a list of [FIELD, op, value], e.g. [["BATCH_DATE", ">=", "07/01/2026"], ["STATE", "=", "Posted"]]'
def _listed(x, what: str) -> list:
    if x in (None, ''): return []
    if isinstance(x, (list, tuple)): return list(x)
    s = str(x).strip()
    if s.startswith('['):
        try: return list(json.loads(s))
        except ValueError: pass
    if what == 'filters': raise IntacctError(f'{FILTER_SHAPE} - not {s[:80]!r}. Nothing was sent.')
    if what == 'values': return [v.strip() for v in s.split(',') if v.strip()]     # a value may hold a space ("Northwind West"), never a comma
    return [f for f in re.split(r'[\s,]+', s) if f]

def _filters(x) -> list:
    "The conditions: one given without its outer list ([FIELD, op, value]) is that one condition, never read an item at a time."
    got = _listed(x, 'filters')
    return [got] if got and isinstance(got[0], str) else got

# ...an order the same way: [[FIELD, dir], ...], "FIELD desc, OTHER", a flat [FIELD, dir, ...] or JSON of any of them. Its grammar is
# FIELD followed by an optional asc/desc, so the words are walked as that, and a field alone is ascending
_DIRS = {'asc': 'ascending', 'ascending': 'ascending', 'desc': 'descending', 'descending': 'descending'}
def _order(x) -> list:
    out = []
    for w in (w for i in _listed(x, 'order') for w in re.split(r'[\s,]+', ' '.join(map(str, i)) if isinstance(i, (list, tuple)) else str(i)) if w):
        if w.lower() in _DIRS and out: out[-1] = (out[-1][0], _DIRS[w.lower()])
        else: out.append((w, 'ascending'))
    return out

RECORD_SHAPE = 'the record is an object of FIELD: value, e.g. {"VENDORID": "V100", "NAME": "Payworth"}'
def _record(x):
    "A write's record as given: an object, or JSON text of one. Anything else says the shape and nothing is sent."
    if not x or isinstance(x, dict): return x
    if isinstance(x, str) and x.strip().startswith('{'):
        try:
            if isinstance(got := json.loads(x), dict): return got
        except ValueError: pass
    raise IntacctError(f'{RECORD_SHAPE} - not {str(x)[:80]!r}. Nothing was sent.')


def query(cfg, obj, fields=None, filters=None, limit=PAGE, order=None):
    """readByQuery, paged until `limit` is reached. Fields default to every one the object has
    (fields_of - GLBATCH refuses `*`), because a report asking for 'the vendor list' should not have
    to know that vendors carry forty columns - and asking Intacct is cheaper than being wrong about it."""
    fields, filters, order = _listed(fields, 'fields'), _filters(filters), _order(order)
    fields = fields or [f['ID'] for f in fields_of(cfg, obj) if f.get('ID')] or ['*']
    out, offset = [], 0
    while len(out) < limit:
        page = min(PAGE, limit - len(out))
        def fill(fn):
            q = _el(fn, 'query')
            _el(q, 'object', obj)
            sel = _el(q, 'select')
            for f in fields: _el(sel, 'field', f)
            _filter_xml(q, filters)
            if order:
                o = _el(q, 'orderby')
                for f, d in order: _el(_el(o, d), 'field', f)
            _el(q, 'pagesize', page); _el(q, 'offset', offset)
            opts = _el(q, 'options'); _el(opts, 'showprivate', 'true'); _el(opts, 'returnformat', 'xml')
        res = _send(cfg, fill)
        batch = _rows(res)
        out.extend(batch)
        data = next(res.iter('data'), None)
        remaining = int((data.get('numremaining') or 0) if data is not None else 0)
        # both conditions matter: a short page means the server ran out, numremaining means it
        # says so. Trusting only the second loops forever on an object that omits the attribute.
        if not batch or len(batch) < page or remaining <= 0: break
        offset += len(batch)
    return out[:limit]


def fields_of(cfg, obj):
    """What this company's copy of the object actually has, custom fields included. This is the
    call that lets someone write a report in English and get one built against the real schema."""
    res = _send(cfg, lambda fn: _el(_el(fn, 'lookup'), 'object', obj))
    return [{'ID': f.findtext('ID') or '', 'LABEL': f.findtext('LABEL') or '',
             'DATATYPE': f.findtext('DATATYPE') or ''}
            for f in res.iter('Field')]


# ── writing ─────────────────────────────────────────────────────────────────────────────
# The gateway writes the same way it reads: generically, by object. So there is no create_bill,
# create_vendor, create_journal_entry here for the same reason there are no per-object read
# wrappers - each would be a hardcoded field list that goes stale, and `fields_of` already asks
# the company's own schema. One create, one update, any object.
#
# What keeps this safe is NOT this module: the Intacct card ships at scope `read` (scopes.py), so
# an agent calling these through /api/tools/run is refused. It reaches them only by PROPOSING
# (proposals.py, run_tool), and the owner approves the proposal on the task. That is the same road
# a QuickBooks bill takes, and it is deliberate: nothing posts to the books on an agent's say-so.

def _record_xml(parent, fields):
    """A record as the gateway wants it. A scalar becomes an element; a dict becomes a nested
    element (`{'VENDORID': 'V1'}`); a list becomes REPEATED children named by dropping one
    trailing S from the key, which is how Intacct spells line items - APBILLITEMS holds
    APBILLITEM. Nest a dict explicitly when an object does not follow that rule."""
    for k, v in (fields or {}).items():
        if isinstance(v, dict):
            _record_xml(_el(parent, k), v)
        elif isinstance(v, (list, tuple)):
            holder = _el(parent, k)
            child = k[:-1] if k.upper().endswith('S') else k
            for item in v:
                if isinstance(item, dict): _record_xml(_el(holder, child), item)
                else: _el(holder, child, item)
        else:
            _el(parent, k, '' if v is None else v)


def _written(res, obj, verb):
    """What came back: the key Intacct assigned and the record it echoed, so the owner's receipt
    names a real document number rather than 'success'."""
    rows = _rows(res)
    rec = rows[0] if rows else {}
    key = res.findtext('.//result/key') or rec.get('RECORDNO') or rec.get('RECORDKEY') or ''
    return {'verb': verb, 'object': obj, 'key': str(key), 'record': rec}


def create(cfg, obj, record):
    """Create ONE record of `obj` (APBILL, VENDOR, GLBATCH…) from a field dict. Returns the key
    Intacct assigned. Raises IntacctError on the usual 200-with-failure."""
    if not str(obj or '').strip(): raise IntacctError('no Intacct object to create')
    record = _record(record)
    if not record: raise IntacctError(f'nothing to put in the new {obj} - give it fields')
    # the same record posted again is the same controlid, and uniqueid=true has the gateway refuse
    # it instead of booking a second bill (audit 2026-09-02)
    import hashlib
    key = 'tq-' + hashlib.sha1(json.dumps({'obj': obj, 'record': record}, sort_keys=True, default=str).encode()).hexdigest()[:24]
    res = _send(cfg, lambda fn: _record_xml(_el(_el(fn, 'create'), obj), record), key, unique=True)
    logger.info(f"intacct: created {obj} in company {cfg['company_id']}")
    return _written(res, obj, 'create')


def update(cfg, obj, record):
    """Change ONE existing record. The record MUST carry the key Intacct knows it by (RECORDNO,
    or the object's own id field such as VENDORID) - without one the gateway would have to guess
    which row is meant, and a write that guesses is the one thing this must never do."""
    if not str(obj or '').strip(): raise IntacctError('no Intacct object to update')
    record = _record(record)
    keys = [k for k in (record or {}) if k.upper() in ('RECORDNO', 'RECORDKEY', 'KEY', f'{obj.upper()}ID')]
    if not keys:
        raise IntacctError(f'an update to {obj} needs the record it is changing - include RECORDNO or {obj.upper()}ID')
    res = _send(cfg, lambda fn: _record_xml(_el(_el(fn, 'update'), obj), record))
    logger.info(f"intacct: updated {obj} {record.get(keys[0])} in company {cfg['company_id']}")
    return _written(res, obj, 'update')


def probe(cfg):
    """One real call for the Test button: log in, then read the company's own record. A green
    card that only proves the password was accepted hides the usual failure, which is an API
    user with no permission on anything worth reading."""
    sid, end = login(cfg, force=True)
    try: n = len(query(cfg, 'LOCATION', ['LOCATIONID', 'NAME'], limit=50))
    except IntacctError as e: return f'login OK for {cfg["company_id"]}, but reads are refused: {e}'
    return f'login OK for {cfg["company_id"]} · {n} location(s) readable · session {sid[:8]}…'
