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


# ANY CALL OF THE VENDOR'S OWN API, NOT A SHORT LIST OF OURS (the owner, 2026-12-30, of an agent sent to GoHighLevel's website for what its API does: "are
# you going to build the api tool finder an dmake sure it uses it"): 12 of 109 rows could write, each only to the paths typed here, and the rest was
# "use its website". A call no row lists is a write like any other - on the card's own host, with its key - and always his own press (yolo.review_tool):
# nobody has said what it reaches. Not where the card promises to read only (`reads_only`), nor on a sign-in that was granted reading alone.
VERBS = ('POST', 'PUT', 'PATCH', 'DELETE')
READ_GRANTS = ('google', 'graph', 'powerbi', 'smart')
def opened(s: dict) -> bool: return not (s.get('reads_only') or s.get('writes_only') or s['auth'] in READ_GRANTS)
def types() -> tuple: return tuple(t for t, r in apireads.table().items() if r.get('writes') or opened(r))
def unlisted(p: dict) -> bool:
    "Is this proposal a write no row lists - so nothing here knows whom it reaches?"
    t = str(p.get('type') or '')
    s = apireads.table().get(t[:-6]) if t.endswith('_write') else None
    return bool(s) and not allowed(s, str(p.get('method') or _first(s)).strip().upper(), str(p.get('path') or '').split('?')[0])
def _first(s: dict) -> str: return s['writes'][0][0] if s.get('writes') else 'POST'
def rtype(t: str) -> str: return f'{t}_write'
def says() -> dict: return {rtype(t): r['write_says'] for t, r in apireads.table().items() if r.get('writes') and r.get('write_says')}


class NotAWrite(PermissionError, ValueError):
    "A method and path the row does not list as a write: refused before anything leaves."


def _said(p: str) -> str: return re.sub(r'\[\^/\]\+|\[0-9\]\+', '<id>', p).replace('\\.', '.')     # a pattern as a reader writes the path
def _no(t: str, s: dict, method: str, bare: str) -> NotAWrite:
    from .connectorops import by_site
    if opened(s): return NotAWrite(f"{s['title']}: {method} is not a write - {', '.join(VERBS)} are, and a GET is {t}_read")
    return NotAWrite(f"{s['title']}: {method} {bare} is not one of the writes this card makes - {by_site(t)}. It makes: {_listed(s)}")
def _to(t: str, cfg: dict, key: str, method, path: str) -> tuple:
    "(method, path, its bare path) of a write the row lists - else refused, before anything is raised or sent."
    s, m = apireads.table()[t], str(method or _first(apireads.table()[t])).strip().upper()
    path = apireads._path(apireads._names(apireads._path(path), apireads.Fields(t, cfg, key)))
    if not allowed(s, m, bare := path.split('?')[0]) and not (opened(s) and m in VERBS): raise _no(t, s, m, bare)
    return m, path, bare
def _listed(s: dict) -> str: return ', '.join(f'{m} {_said(p)}' for m, p in s.get('writes') or ())
def allowed(s: dict, method: str, bare: str) -> bool: return any(m == method and re.fullmatch(p, bare) for m, p in s.get('writes') or ())


def _highlevel(cfg, key, method, path, body, params, headers, query):
    location = apireads._names('{location_id}', apireads.Fields('gohighlevel', cfg, key))
    if '?' in path or params or not isinstance(body, dict) or 'locationId' in body or 'location_id' in body:
        raise NotAWrite('Send only the JSON body. The GoHighLevel card selects the location.')
    headers['Version'] = 'v4'
    if path.startswith('/workflows'):
        query['locationId'] = location
        if path.endswith('/status') and body not in ({'status': 'published'}, {'status': 'draft'}): raise NotAWrite('Send {"status": "published"} or {"status": "draft"}.')
        return
    if 'stages' in body and (not isinstance(body['stages'], list) or not body['stages'] or
                             not all(isinstance(s, dict) and isinstance(s.get('id', ''), str) for s in body['stages'])):
        raise NotAWrite('Send a nonempty list of pipeline stages with existing IDs as strings.')
    if method == 'PUT':
        # A stage left out is deleted, its opportunities moved and its triggers dropped. Read again at the press: only what the card named goes.
        gone = [s['id'] for s in _stages(cfg, key, path, body, location)[1]]
        if sorted(gone) != sorted(cfg.get('_removes') or []):
            raise NotAWrite('This leaves out pipeline stages its card did not name, which would delete them. Read the pipeline again and raise the change again.')


def _stages(cfg, key, path, body, location) -> tuple:
    "(the pipeline as it stands, the stages of it that `body` leaves out - which HighLevel then deletes)."
    pid = path.rsplit('/', 1)[1]
    if not re.fullmatch('[a-zA-Z0-9_-]+', pid): raise NotAWrite('Invalid pipeline ID')
    current = next((p for p in apireads.get('gohighlevel', cfg, key, '/opportunities/pipelines')['pipelines'] if p.get('id') == pid), None)
    if not current or current.get('locationId', location) != location: raise NotAWrite('Pipeline not found in the selected GoHighLevel location')
    if 'stages' not in body: return current, []
    has, kept = current.get('stages') or [], [s['id'] for s in body['stages'] if 'id' in s]
    ids = [s.get('id') for s in has]
    if not ids or not all(ids) or len(kept) != len(set(kept)) or not set(kept) <= set(ids):
        raise NotAWrite('Read the pipeline again: give each stage that stays its own existing ID, once.')
    if not kept: raise NotAWrite('At least one existing stage has to stay.')
    return current, [s for s in has if s['id'] not in kept]


def checker(t: str):
    "reports.CHECKS for one card's writes: one the row does not list is answered as it is asked - a card for it could only fail at his press."
    def run(cfg):
        if cfg.get('path'): _to(t, cfg, cfg.get('api_key') or '', cfg.get('method'), str(cfg['path']))
        return check(cfg) if t == 'gohighlevel' else _make(cfg) if t == 'make' and cfg.get('path') and not unlisted({**cfg, 'type': 'make_write'}) else {}
    return run


def _make(cfg: dict) -> dict:
    """A Make scenario by its name, read as its card is raised: what the press does, the apps it reaches, and what would stop it - Make's API
    answers an id alone, and what a scenario does when it runs (mail, posts, records) is nowhere in the call."""
    sid, act = str(cfg['path']).split('?')[0].strip('/').split('/')[1:3]
    s = apireads.get('make', cfg, cfg.get('api_key') or '', f'/scenarios/{sid}').get('scenario') or {}
    if not s.get('name'): raise NotAWrite(f'Make has no scenario {sid} this key can see')
    if act == 'run' and s.get('isinvalid'): raise NotAWrite(f"Make marks the scenario \"{s['name']}\" as not valid, so it cannot run until it is fixed in Make")
    apps = ', '.join(dict.fromkeys(map(str, s.get('usedPackages') or [])))
    does = {'run': 'run the scenario {} now', 'start': 'turn on the scenario {}', 'stop': 'turn off the scenario {}'}[act]
    return {'checked': {'does': does.format(f"\"{s['name']}\""), 'rows': [*([['Apps it uses', apps]] if apps else []), ['It is now', 'on' if s.get('isActive') else 'off']]}}


def _names(xs) -> str: return ', '.join(f'"{x}"' for x in xs)
def check(cfg: dict) -> dict:
    """{checked: {does, removes, rows}}: a GoHighLevel write by the names of what it changes, read off the account as its card is raised
    (reports.CHECKS) - the pipeline and each stage it deletes, never an id alone. The press deletes those and no others (_highlevel)."""
    path, body, key = str(cfg.get('path') or ''), cfg.get('body') if isinstance(cfg.get('body'), dict) else {}, cfg.get('api_key') or ''
    method, location = str(cfg.get('method') or 'POST').upper(), apireads._names('{location_id}', apireads.Fields('gohighlevel', cfg, key))
    if method == 'PUT' and path.endswith('/status'):
        wid = path.split('/')[2]
        flow = next((w for w in apireads.get('gohighlevel', cfg, key, '/workflows').get('workflows') or [] if w.get('id') == wid), None)
        if not flow: raise NotAWrite('Workflow not found in the selected GoHighLevel location')
        on = body.get('status') == 'published'
        return {'checked': {'does': f"{'publish' if on else 'turn off'} the workflow \"{flow.get('name')}\"",
                            'rows': [['What happens', 'It starts running by itself: its emails, texts and tasks go out' if on else 'It goes back to a draft and stops running']]}}
    if method != 'PUT': return {}
    pipe, gone = _stages(cfg, key, path, body, location)
    if not gone: return {'checked': {'does': f"change the pipeline \"{pipe.get('name')}\""}}
    first = min((s for s in body['stages']), key=lambda s: s.get('position', 0) if isinstance(s.get('position', 0), (int, float)) else 0)
    return {'checked': {'does': f"delete {len(gone)} stage{'s' * (len(gone) != 1)}, {_names(s.get('name') for s in gone)}, from the pipeline \"{pipe.get('name')}\"",
                        'removes': [s['id'] for s in gone],
                        'rows': [['Deletes', ', '.join(str(s.get('name')) for s in gone)], ['Stays', ', '.join(str(s.get('name')) for s in body['stages'])],
                                 ['Opportunities in them', f"move to {first.get('name')}"], ['Workflow triggers on them', 'are deleted']]}}


def call(t: str, cfg: dict, key: str, method: str, path: str, body=None, params: dict | None = None, store=None):
    "One write, exactly as given: the row's method and path only, the card's key where its reads carry it."
    s, m = apireads.table()[t], str(method or 'POST').strip().upper()
    if t not in types(): raise NotAWrite(f"{s['title']} has no writes on this card - its reads are {t}_read")
    m, path, bare = _to(t, cfg, key, m, path)                             # ...before any sign-in or token swap: a refused write reaches nobody
    if t == 'greptile':
        # The same endpoint also accepts raw diffs and can publish a review.
        # This card only asks Greptile to fetch an existing PR by reference.
        if (path != bare or params or not isinstance(body, dict)
                or set(body) - {'changeType', 'repositoryId', 'mergeRequestKey', 'instructions', 'post'}
                or body.get('changeType') != 'MERGE_REQUEST' or body.get('post', False) is not False
                or not isinstance(body.get('repositoryId'), str) or not body['repositoryId'].strip()
                or not isinstance(body.get('mergeRequestKey'), str) or not re.fullmatch('[1-9][0-9]{0,254}', body['mergeRequestKey'])
                or ('instructions' in body and (not isinstance(body['instructions'], str) or not 1 <= len(body['instructions']) <= 2000))):
            raise NotAWrite('Greptile needs a repositoryId, changeType MERGE_REQUEST and a PR number as mergeRequestKey, all strings. Only private reviews are supported.')
        body = {**body, 'post': False}
    base, h, q, _ = apireads.request_parts(t, cfg, key, store)
    if t == 'gohighlevel': _highlevel(cfg, key, m, path, body, params, h, q)
    kw = dict(headers={'Accept': 'application/json', **h}, params={**(params or {}), **q}, timeout=60 if t == 'make' else TIMEOUT, allow_redirects=False)      # ...Make holds a run it is asked to wait for up to 40 s
    if body is not None: kw['data' if s.get('write_as') == 'form' else 'json'] = body
    r = apireads.sent(s, requests.request, m, apireads.url_of(t, cfg, path, base), write=True, **kw)
    if t == 'gohighlevel' and r.status_code == 403 and 'WORKFLOW_API_NOT_ENABLED_FOR_LOCATION' in r.text:
        raise apireads.no(r, 'HighLevel has not enabled the workflow API for this sub-account. Signing in again will not enable it.')
    if t == 'make' and bare.endswith('/run') and (r.status_code == 408 or r.status_code >= 500):
        raise apireads.no(r, f'Make answered {r.status_code} before the run ended - it may still be running: read {bare[:-4]}/logs before it is run again')
    if r.status_code >= 300 or apireads.refused(s, r): raise apireads.answered(s, apireads.auth_of(s, cfg), r, s.get('write_scope') or 'write access')
    try: j = r.json()
    except ValueError: return r.text
    # ...a run Make answers 200 for and says ended in an error (status 3) is never "done"
    if t == 'make' and isinstance(j, dict) and str(j.get('status')) == '3':
        raise RuntimeError(f"Make ran the scenario and it ended in an error - read {bare[:-4]}/executions/{j.get('executionId')} for what failed")
    return j


def runner(t: str):
    "The `<type>_write` executor for one card: {method, path, body} -> (what was done, the JSON it answered)."
    s = apireads.table()[t]
    def run(cfg):
        from .reports import json_body
        if not cfg.get('path'): raise RuntimeError(f"{s['title']} needs the path to write - e.g. {s.get('write_example') or _listed(s) or '/<path from its docs>'}")
        m = str(cfg.get('method') or _first(s)).upper()
        j = call(t, cfg, cfg.get('api_key') or '', m, cfg['path'], cfg.get('body') if isinstance(cfg.get('body'), (dict, list)) else None,
                 cfg.get('params') if isinstance(cfg.get('params'), dict) else None, cfg.get('store'))
        return f"{s['title']}: {m} {cfg['path']} done", json_body(j)
    ex = s.get('write_example') or (s['writes'][0][1] if s.get('writes') else '/<path>')
    run.__doc__ = (f'{{"method": "{_first(s)}", "path": "{ex}", "body": {{}}}} - a write under {s["title"]}\'s API with the card\'s key, '
                   + (f'only to: {_listed(s)}. ' if not opened(s) else f'to any path of it{": " + _listed(s) if s.get("writes") else ""}. api_docs finds the others. ')
                   + 'It runs on his press.')
    if t == 'greptile':
        run.__doc__ = ('{"method":"POST","path":"/code-reviews","body":{"repositoryId":"104829","changeType":"MERGE_REQUEST","mergeRequestKey":"42","post":false}} '
                       'Use greptile_read /repositories to resolve the repository and /code-reviews to avoid duplicate runs. '
                       'Use the returned id with GET /code-reviews/<id> and verify headCommitKey before acting on findings.')
    if t == 'gohighlevel':
        run.__doc__ = ('{"method":"POST","path":"/opportunities/pipelines","body":{}} - or PUT /opportunities/pipelines/<id>: read first, send every stage '
                       'that stays with its ID; one left out is deleted. POST /workflows drafts, PUT /workflows/<id>/status publishes. Omit locationId.')
    return run
