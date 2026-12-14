"""Agent tools: thousands of paid endpoints behind one key, ONE road whatever the provider (the owner, 2026-12-10: "it should be connection card
as a tool provider like treg" - "make sure treg.to works as well.. same cloud agent").

treg (treg.to) and Monid (monid.ai) sell the same thing: a catalogue of third-party endpoints - scrapers, enrichment, search, social - billed per
call to one balance. Each is one card in the Agent tools group, and every card of the kind gets the same three tools, its type the prefix:

- `<card>_search`  - the catalogue searched by the job. A read: it spends nothing and changes nothing.
- `<card>_inspect` - one endpoint's input schema and price, so the call is right the first time; or a run's result, by its id. A read.
- `<card>_call`    - runs one endpoint. A WRITE (scopes.ACTIONS), so an agent's call is his card (locked rule 9): it spends his money, and the
  same door reaches endpoints that publish and order. ONE EXCEPTION, decided by a stored fact and never a model: an endpoint this card's own
  catalogue last priced at exactly 0 spends nothing, and runs unpressed (scopes.kind_of reads `free`). An endpoint never searched or inspected
  has no price on record, so it is a card.

A provider is only what differs: its endpoints and its answers. Everything an agent sees - fields, rows, errors with the way past - is said here,
once. Both are plain REST over HTTPS (treg's documented door for a product is HTTP; its MCP server's arguments are not published, so only the
card's Test - its `balance` tool - goes through MCP, where a token is checked).
"""
import json
import time

import requests

TIMEOUT = 60
WAIT = 120             # a Monid run that answered 202 is polled this long before it is said still running, with its id to read it by
SHOWN = 60_000         # an answer's characters handed back whole up to here; past it, cut, saying how much was left out
PRICES = 'agentmarket_prices'      # Taskuary's record of each endpoint's price as its catalogue last said it: {"<card>:<id>": free?}
KEPT = 2000


class Treg:
    """treg.to: GET /catalog/search, GET /catalog/endpoints/<id> (both open), POST|GET /call/<id> with X-Treg-Token (llms.txt, integrate.md)."""
    title, base, home = 'treg', 'https://treg.to', 'treg.to'
    # Their catalogue's median endpoint is $0.002; treg applies NO ceiling of its own on a direct call - this header is the only one
    MAX_COST = '0.25'

    def base_of(self, cfg): return (str(cfg.get('url') or self.base).rstrip('/').removesuffix('/mcp')) or self.base

    def search(self, cfg, q, limit):
        d = _ok(self, requests.get(f'{self.base_of(cfg)}/catalog/search', params={'q': q, 'limit': limit}, timeout=TIMEOUT))
        return [{'id': r.get('id'), 'does': r.get('summary') or r.get('name'), 'provider': r.get('provider_display') or r.get('provider'),
                 'price': self.said(r.get('cost')), 'free': self.free(r.get('cost')),
                 'reliability': (r.get('observed') or {}).get('ok_rate')} for r in (d.get('results') or [])[:limit]]

    def inspect(self, cfg, eid):
        d = _ok(self, requests.get(f'{self.base_of(cfg)}/catalog/endpoints/{eid}', timeout=TIMEOUT), eid)
        e = d.get('endpoint') or d
        return {'id': e.get('id') or eid, 'does': e.get('summary') or e.get('name'), 'method': e.get('method') or 'POST',
                'input': e.get('input'), 'example': e.get('test_request'), 'price': self.said(e.get('cost')), 'free': self.free(e.get('cost')),
                'notes': [n for n in ((e.get('cost') or {}).get('note'), (e.get('input') or {}).get('note'), e.get('status_note')) if n]}

    def call(self, cfg, eid, args):
        e = self.inspect(cfg, eid)          # ...its method: a catalogue tool runs on the one it lists (open, costs nothing)
        url, hdr = f"{self.base_of(cfg)}/call/{eid}", {'X-Treg-Token': _token(self, cfg),
                                                      'X-Treg-Route-Max-Cost': str(cfg.get('max_cost') or self.MAX_COST)}
        get = str(e['method']).upper() == 'GET'
        r = requests.request(e['method'], url, headers=hdr, timeout=_secs(cfg), **({'params': args} if get else {'json': args}))
        out = _ok(self, r, eid, raw=True)
        cost = r.headers.get('X-Treg-Cost-Micro')
        return {'output': out, 'run': r.headers.get('X-Treg-Call-Id'), 'cost_usd': int(cost) / 1e6 if str(cost or '').isdigit() else None,
                'empty': r.headers.get('X-Treg-Result-State') == 'empty' or None, 'served_by': r.headers.get('X-Treg-Served-By')}

    def result(self, cfg, run):
        r = requests.get(f'{self.base_of(cfg)}/calls/{run}/result', headers={'X-Treg-Token': _token(self, cfg)}, timeout=TIMEOUT)
        return {'run': run, 'output': _ok(self, r, raw=True)}

    def check(self, cfg) -> str:
        from . import mcp
        s = mcp._session({'url': f'{self.base_of(cfg)}/mcp/', 'token': _token(self, cfg), 'timeout': TIMEOUT})
        try: res = s.call_tool('balance', {})
        finally: s.close()
        said = ' '.join(b.get('text', '') for b in res.get('content') or [] if b.get('type') == 'text').strip()
        if res.get('isError'): raise RuntimeError(f'treg refused the token: {said[:200]} - paste a current one from {self.home}')
        return f'treg answered: {said[:200] or "the token works"}'

    @staticmethod
    def free(cost) -> bool:
        c = cost if isinstance(cost, dict) else {}
        return not c.get('varies') and _zero(c.get('usd', c.get('value')))

    @staticmethod
    def said(cost) -> str:
        c = cost if isinstance(cost, dict) else {}
        if Treg.free(c): return 'free'
        usd = c.get('usd', c.get('value'))
        return (f"${usd:g} per {c.get('unit') or 'call'}" if isinstance(usd, (int, float)) else 'price not listed') + (' (varies)' if c.get('varies') else '')

    @staticmethod
    def refused(status, d, eid) -> str:
        det = d.get('detail')
        code = f"{d.get('_code') or ''} {d.get('error') or ''} {det.get('error') if isinstance(det, dict) else ''}"
        if status == 401: return f'treg refused the token - paste a current one on the treg card (from {Treg.home})'
        if 'route_max_cost' in code: return "it costs more than the card's max cost per call - raise max cost on the treg card, or ask for fewer rows"
        if status == 402: return f'the treg balance is empty - top it up at {Treg.home} (Team → Billing), or connect your own key for that provider there'
        if status == 404 and eid: return f"treg has no endpoint '{eid}' - find its id with treg_search"
        return ''


class Monid:
    """monid.ai: POST /v1/discover, /v1/inspect, /v1/run (then GET /v1/runs/<id> while 202), GET /v1/wallet/balance - Bearer key (docs.monid.ai)."""
    title, base, home = 'Monid', 'https://api.monid.ai', 'monid.ai'

    def base_of(self, cfg): return self.base     # one host: a card's key is never sent anywhere else

    def _post(self, cfg, path, body, eid=''):
        return _ok(self, requests.post(f'{self.base}{path}', json=body, headers=self._hdr(cfg), timeout=_secs(cfg)), eid)

    def _hdr(self, cfg): return {'Authorization': f'Bearer {_token(self, cfg)}'}

    @staticmethod
    def _split(eid):
        p, _, e = str(eid).partition(':')
        if not (p and e.startswith('/')): raise ValueError(f"a Monid id is provider:/endpoint, as monid_search lists it - not '{eid}'")
        return p, e

    def search(self, cfg, q, limit):
        d = self._post(cfg, '/v1/discover', {'query': q, 'limit': max(1, min(int(limit), 20))})
        return [{'id': f"{r.get('provider')}:{r.get('endpoint')}", 'does': r.get('description'), 'provider': r.get('providerName') or r.get('provider'),
                 'price': self.said(r.get('price')), 'free': self.free(r.get('price'))} for r in d.get('results') or []]

    def inspect(self, cfg, eid):
        p, e = self._split(eid)
        d = self._post(cfg, '/v1/inspect', {'provider': p, 'endpoint': e}, eid)
        return {'id': eid, 'does': d.get('summary') or d.get('description'), 'input': d.get('input') or d.get('inputSchema'), 'price': self.said(d.get('price')),
                'free': self.free(d.get('price')), 'notes': [*(d.get('notes') or []), *((d.get('price') or {}).get('notes') or [])], 'docs': d.get('docUrl')}

    def call(self, cfg, eid, args):
        p, e = self._split(eid)
        r = requests.post(f'{self.base}/v1/run', json={'provider': p, 'endpoint': e, 'input': args}, headers=self._hdr(cfg), timeout=_secs(cfg))
        run = _ok(self, r, eid)
        end = time.monotonic() + float(cfg.get('wait') or WAIT)
        while run.get('status') in ('READY', 'RUNNING') or r.status_code == 202 and not run.get('status'):
            if time.monotonic() >= end: return {'run': run.get('runId'), 'status': 'RUNNING', 'next': f"still running on Monid - read it with monid_inspect {{\"run\": \"{run.get('runId')}\"}}"}
            time.sleep(2)
            r = requests.get(f"{self.base}/v1/runs/{run['runId']}", headers=self._hdr(cfg), timeout=TIMEOUT)
            run = {**_ok(self, r), 'runId': run['runId']}
        return self._done(run)

    def _done(self, run):
        if run.get('status') == 'FAILED':
            raise RuntimeError(f"the Monid run {run.get('runId')} failed on Monid's side: {str((run.get('providerResponse') or {}).get('error') or run.get('error') or 'no reason given')[:300]}")
        pr = run.get('providerResponse') or {}
        st = int(pr.get('httpStatus') or 200)
        if st == 404: return {'run': run.get('runId'), 'output': None, 'empty': True, 'cost_usd': (run.get('cost') or {}).get('value')}
        if st >= 400:
            why = 'the provider is rate-limiting - wait a minute, or pick another endpoint from monid_search' if st == 429 else \
                  'the provider failed - try again, or another endpoint from monid_search' if st >= 500 else 'the provider refused the input - check it against monid_inspect'
            raise RuntimeError(f"Monid's provider answered {st}: {str(pr.get('error') or '')[:300]} - {why}")
        return {'run': run.get('runId'), 'output': run.get('output'), 'results': run.get('resultCount'),
                'cost_usd': (run.get('cost') or {}).get('value', (run.get('billing') or {}).get('amount'))}

    def result(self, cfg, run):
        return self._done({**_ok(self, requests.get(f'{self.base}/v1/runs/{run}', headers=self._hdr(cfg), timeout=TIMEOUT)), 'runId': run})

    def check(self, cfg) -> str:
        b = _ok(self, requests.get(f'{self.base}/v1/wallet/balance', headers=self._hdr(cfg), timeout=TIMEOUT))
        bal = b.get('balance') or {}
        got = self.search(cfg, 'reddit posts', 1)
        return f"Monid answered: wallet {bal.get('value')} {bal.get('currency') or 'USD'}; its catalogue searched ({len(got)} found)"

    @staticmethod
    def amount(money):
        # Current catalogue uses USD money objects. Older endpoints returned a number.
        if isinstance(money, dict):
            if money.get('currency') != 'USD': return None
            money = money.get('value')
        return money if isinstance(money, (int, float)) and not isinstance(money, bool) else None

    @staticmethod
    def free(price) -> bool:
        p = price if isinstance(price, dict) else {}
        return (p.get('type') in ('PER_CALL', 'PER_RESULT') and _zero(Monid.amount(p.get('amount')))
                and (p.get('flatFee') is None or _zero(Monid.amount(p['flatFee'])))
                and not any(p.get(k) for k in ('tiers', 'variants', 'selectors', 'default', 'period')))

    @staticmethod
    def said(price) -> str:
        p = price if isinstance(price, dict) else {}
        if Monid.free(p): return 'free'
        a = Monid.amount(p.get('amount'))
        fee = Monid.amount(p['flatFee']) if p.get('flatFee') is not None else 0
        per = {'PER_CALL': 'call', 'PER_RESULT': 'result'}.get(p.get('type'))
        if not per or a is None or fee is None or (not a and not fee):
            return f"priced {str(p.get('type') or 'unlisted').lower().replace('_', ' ')} - see monid_inspect"
        return f'${a:g} per {per}' + (f" + ${fee:g} a call" if fee else '')

    @staticmethod
    def refused(status, d, eid) -> str:
        if status == 401: return f'Monid refused the key - paste a current one (monid_live_...) on the Monid card, from {Monid.home}'
        if status == 402: return f'the Monid wallet is empty - top it up at {Monid.home}'
        if status == 404 and eid: return f"Monid has no endpoint '{eid}' - find its id with monid_search"
        return ''


PROVIDERS = {'treg': Treg(), 'monid': Monid()}
CALLS = {f'{p}_call' for p in PROVIDERS}


def _zero(v) -> bool: return isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0


def _secs(cfg) -> float:
    try: return max(5.0, min(float(cfg.get('timeout') or TIMEOUT), 600.0))
    except (TypeError, ValueError): return TIMEOUT


def _token(prov, cfg) -> str:
    if not (t := str(cfg.get('token') or '').strip()):
        raise RuntimeError(f'no {prov.title} key saved - create one at {prov.home} and paste it on the {prov.title} card under Connections')
    return t


def _ok(prov, r, eid='', raw=False):
    "The answer as data, or the provider's refusal said with the way past it."
    try: d = r.json()
    except ValueError: d = None
    if r.status_code < 400: return d if d is not None or not raw else r.text
    body = d if isinstance(d, dict) else {}
    hint = prov.refused(r.status_code, {**body, '_code': r.headers.get('X-Treg-Error-Code')}, eid)
    told = body.get('message') or body.get('detail') or body.get('error') or (r.text or '')[:300]
    told = told if isinstance(told, str) else json.dumps(told)[:300]
    if not hint and isinstance(body.get('hint'), str): hint = body['hint']
    raise RuntimeError(f"{prov.title} answered {r.status_code}: {told[:300]}" + (f' - {hint}' if hint else ''))


def _out(head, data):
    "(headline, the answer as JSON) - whole up to SHOWN characters, else cut there, saying how much was left out."
    body = json.dumps(data, ensure_ascii=False, default=str, indent=1)
    if len(body) > SHOWN: body = body[:SHOWN] + f'\n... {len(body) - SHOWN:,} of {len(body):,} characters left out'
    return head, body


# ── THE PRICE ON RECORD: what this card's catalogue last said, written as it was read, read by scopes.kind_of ──────────────────────────────
def _note(cfg, card, rows):
    if not (store := cfg.get('store')) or not rows: return
    try:
        had = json.loads(store.get_setting(PRICES) or '{}')
        had = had if isinstance(had, dict) else {}
        for r in rows:
            if r.get('id'): had.pop(k := f"{card}:{r['id']}", None); had[k] = bool(r.get('free'))
        store.set_setting(PRICES, json.dumps(dict(list(had.items())[-KEPT:])), 'taskuary')
    except Exception: pass         # ...an unwritten price leaves the call a card: the fact is missing, never assumed


def free(store, action, cfg) -> bool:
    "Is this call of `<card>_call` an endpoint its catalogue last priced at exactly 0 - Taskuary's record, never the caller's say-so?"
    a = str(action or '').strip().lower()
    if a not in CALLS or store is None: return False
    card, eid = a[:-5], str((cfg or {}).get('id') or '').strip()
    try: had = json.loads(store.get_setting(PRICES) or '{}')
    except Exception: return False
    if not isinstance(had, dict) or not eid: return False
    return had[f'{card}:{eid}'] is True if f'{card}:{eid}' in had else _price_now(store, card, eid)


def _price_now(store, card, eid) -> bool:
    """NO PRICE ON RECORD, THE CATALOGUE ASKED ONCE (the owner, 2026-12-14: a skill naming a free endpoint by its id was a card at every call -
    "this is useless if it asks for permission for every api call"): its inspect spends nothing, and what it says is kept. Unreachable, a card."""
    from .reports import _connector, resolve_cfg
    c = _connector(store, card)
    if not (c and c.get('Active')): return False
    try:
        cfg = {**resolve_cfg(store, {'type': f'{card}_inspect', 'connector_id': c['ConnectorId']}), 'store': store, 'timeout': 10}
        d = PROVIDERS[card].inspect(cfg, eid)
    except Exception: return False
    _note(cfg, card, [{**d, 'id': eid}])
    return d.get('free') is True


def _eid(cfg, tool) -> str:
    if not (eid := str(cfg.get('id') or '').strip()): raise ValueError(f'name the endpoint by its id - {tool}_search lists them')
    return eid


def _args(cfg) -> dict:
    a = cfg.get('args') or {}
    if isinstance(a, str): a = json.loads(a or '{}')
    if not isinstance(a, dict): raise ValueError('args is an object of the endpoint\'s inputs, as its inspect shows them')
    return a


def search(card):
    def run(cfg):
        """{"q": "posts in a subreddit", "limit": 10} - endpoints that do this job, each with its id, what it does and its price. Spends nothing."""
        if not (q := str(cfg.get('q') or cfg.get('query') or '').strip()): raise ValueError('say the job the endpoint should do - the catalogue is searched by what it does')
        rows = PROVIDERS[card].search(cfg, q, int(cfg.get('limit') or 10))
        _note(cfg, card, rows)
        return _out(f'{PROVIDERS[card].title}: {len(rows)} endpoints for {q}', rows)
    return run


def inspect(card):
    def run(cfg):
        """{"id": "an id its search listed", "run": ""} - one endpoint's inputs, price and notes; or, with `run`, the result of a run it started. Spends nothing."""
        p = PROVIDERS[card]
        if (rid := str(cfg.get('run') or '').strip()): return _out(f'{p.title} run {rid}', p.result(cfg, rid))
        d = p.inspect(cfg, _eid(cfg, card))
        _note(cfg, card, [d])
        return _out(f"{p.title}: {d['id']} - {d['price']}", d)
    return run


def call(card):
    def run(cfg):
        """{"id": "an id its search listed", "args": {...}} - runs one endpoint with these inputs and answers its output whole; spends what its price says."""
        p, eid = PROVIDERS[card], _eid(cfg, card)
        d = p.call(cfg, eid, _args(cfg))
        cost = d.get('cost_usd')
        return _out(f"{p.title}: {eid}" + (f' - ${cost:g}' if isinstance(cost, (int, float)) else '') + (' - no match' if d.get('empty') else ''), d)
    return run


def test(store, c) -> str:
    "A card's Test: the key checked against the provider's own account (treg: its balance; Monid: the wallet and one search)."
    from .reports import resolve_cfg
    return PROVIDERS[c['Type']].check(resolve_cfg(store, {'type': f"{c['Type']}_search", 'connector_id': c['ConnectorId']}))


def page(store, url) -> tuple:
    "A public page as markdown through the Monid card's key - the report Reader's Monid road (research.run_reader)."
    from .reports import _connector, BODY_CHARS
    c = _connector(store, 'monid', with_secret=True) if store is not None else None
    if not (c and c.get('Secret') and c.get('Active')):
        raise RuntimeError('a Monid Reader needs the Monid card connected - paste its key under Connections → Agent tools → Monid')
    d = PROVIDERS['monid'].call({'token': c['Secret'], 'timeout': 45, 'wait': 45}, 'litescrape:/web/fetch',
                                {'body': {'url': url, 'respond_with': 'markdown', 'assert_status_code': 200, 'token_budget': 10000}})
    if d.get('status') == 'RUNNING': raise RuntimeError('the Monid read is still running - run the report again in a minute')
    if d.get('empty'): raise RuntimeError(f'Monid found no page at {url}')
    page = d.get('output') or {}
    text, title = str(page.get('content') or '').strip(), str(page.get('title') or '').strip() or url
    return f'{title[:120]} · {len(text)} chars', text[:BODY_CHARS]
