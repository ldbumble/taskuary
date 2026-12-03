"""A VENDOR'S REST API, WRITTEN WITH THE SAME KEY - ONLY WHERE ITS ROW SAYS, ONLY ON HIS PRESS.

The write half of apireads.py, on the same table (apireads.json) and the same key: a row that lists `writes` - each a method and a path
pattern the whole path must match, e.g. ["POST", "/workspaces/[^/]+/time-entries"] - has a `<type>_write` executor:
{"method": "POST", "path": "/workspaces/w1/time-entries", "body": {...}}. A method or path the row does not list is refused before
anything leaves, the path cannot leave the base, and a redirect is not followed. What it is: a write (scopes.ACTIONS), so an agent's call
is a card that waits for his press (locked rule 9) and a schedule never runs one (reports.gate). The row's `write_says`, where it has one,
is what the card says the press does (a text reaching a customer, a post going public); otherwise it says which connection it writes to.
"""
import re
import requests
from . import apireads

TIMEOUT = apireads.TIMEOUT


def types() -> tuple: return tuple(t for t, r in apireads.table().items() if r.get('writes'))
def rtype(t: str) -> str: return f'{t}_write'
def says() -> dict: return {rtype(t): r['write_says'] for t, r in apireads.table().items() if r.get('writes') and r.get('write_says')}


class NotAWrite(PermissionError, ValueError):
    "A method and path the row does not list as a write: refused before anything leaves."


def _said(p: str) -> str: return re.sub(r'\[\^/\]\+|\[0-9\]\+', '<id>', p).replace('\\.', '.')     # a pattern as a reader writes the path
def _listed(s: dict) -> str: return ', '.join(f'{m} {_said(p)}' for m, p in s['writes'])
def allowed(s: dict, method: str, bare: str) -> bool: return any(m == method and re.fullmatch(p, bare) for m, p in s.get('writes') or ())


def call(t: str, cfg: dict, key: str, method: str, path: str, body=None, params: dict | None = None, store=None):
    "One write, exactly as given: the row's method and path only, the card's key where its reads carry it."
    s, m = apireads.table()[t], str(method or 'POST').strip().upper()
    if not s.get('writes'): raise NotAWrite(f"{s['title']} has no writes on this card - its reads are {t}_read")
    path = apireads._path(apireads._names(apireads._path(path), apireads.Fields(t, cfg, key)))
    if not allowed(s, m, bare := path.split('?')[0]):                     # ...before any sign-in or token swap: a refused write reaches nobody
        raise NotAWrite(f"{s['title']}: {m} {bare} is not one of the writes this card makes ({_listed(s)})")
    base, h, q, _ = apireads.request_parts(t, cfg, key, store)
    kw = dict(headers={'Accept': 'application/json', **h}, params={**(params or {}), **q}, timeout=TIMEOUT, allow_redirects=False)
    if body is not None: kw['data' if s.get('write_as') == 'form' else 'json'] = body
    r = apireads.sent(s, requests.request, m, apireads.url_of(t, cfg, path, base), write=True, **kw)
    if r.status_code >= 300 or apireads.refused(s, r): raise apireads.answered(s, apireads.auth_of(s, cfg), r, s.get('write_scope') or 'write access')
    try: return r.json()
    except ValueError: return r.text


def runner(t: str):
    "The `<type>_write` executor for one card: {method, path, body} -> (what was done, the JSON it answered)."
    s = apireads.table()[t]
    def run(cfg):
        from .reports import json_body
        if not cfg.get('path'): raise RuntimeError(f"{s['title']} needs the path to write - e.g. {s.get('write_example') or _listed(s)}")
        m = str(cfg.get('method') or s['writes'][0][0]).upper()
        j = call(t, cfg, cfg.get('api_key') or '', m, cfg['path'], cfg.get('body') if isinstance(cfg.get('body'), (dict, list)) else None,
                 cfg.get('params') if isinstance(cfg.get('params'), dict) else None, cfg.get('store'))
        return f"{s['title']}: {m} {cfg['path']} done", json_body(j)
    ex = s.get('write_example') or s['writes'][0][1]
    run.__doc__ = (f'{{"method": "{s["writes"][0][0]}", "path": "{ex}", "body": {{}}}} - a write under {s["title"]}\'s API with the card\'s key, '
                   f'only to: {_listed(s)}. It runs on his press.')
    return run
