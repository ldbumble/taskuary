"""Project-management inboxes: Jira, Asana, Monday.com, ClickUp and Todoist as trigger
channels. The item that matters from these systems is the one ASSIGNED TO YOU - it lands on
the Timeline and goes through the same triage as mail, so "assigned in Jira" and "asked by
email" end up in the one funnel. Each connector polls its own API with the owner's token.
Writing back - a comment, a move, an assignment, the close-out - is trackers.py, and only ever
on the owner's press (2026-10-25).

Todoist is the odd one: it is a personal list, so most tasks have no assignee at all and
"assigned to me" would match only shared projects. Its poll asks what Todoist itself says
is due instead - a filter query the owner can rewrite on the card.
"""
import json
from datetime import datetime, timezone
from urllib.parse import urlsplit
import requests
from loguru import logger

CAP = 25                     # requested page size


def author_meta(ch: str, uid, member) -> dict:
    """An item's author as senders._item_known reads it: their id on the tracker, and whether the tracker's own payload says they
    are a member of the project (True / False). No id, no author: the item is a stranger's until the owner trusts the project."""
    return {'mail_meta': {'author': f'{ch}:{uid}', **({'member': member} if member is not None else {})}} if uid else {}


def jira_member(a: dict):
    "A Jira account's own word on whether it is the organisation's: 'atlassian' is a licensed user, 'customer' a portal customer."
    t = (a or {}).get('accountType')
    return None if not t else t == 'atlassian'


def _cfg(c):
    try: return json.loads(c.get('ConfigJson') or '{}')
    except ValueError: return {}


def _seed_source(store, c, address: str):
    """The poller walks sources; give this connector one to walk (its site/workspace)."""
    if not any(s['Channel'] == c['Type'] for s in store.list_sources(active_only=False)):
        store.save_source({'Channel': c['Type'], 'Address': address, 'ConnectorId': c['ConnectorId'],
                           'Active': 1}, 'connector-test')


def _iso(iso):
    s = (iso or '').replace('Z', '+00:00')
    if len(s) > 5 and (s[-5] in '+-') and ':' not in s[-5:]: s = f'{s[:-2]}:{s[-2:]}'
    return datetime.fromisoformat(s)


def _stamp(iso: str) -> str:
    """A vendor timestamp (2026-08-23T14:02:11.000+0000 / ...Z) as a local wall-clock stamp."""
    try:
        return _iso(iso).astimezone().strftime('%Y-%m-%d %H:%M:%S')
    except ValueError:
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


# ── Jira ─────────────────────────────────────────────────────────────────────────────────
def _jira_base(c) -> str:
    base = (_cfg(c).get('base_url') or '').strip().rstrip('/')
    if not base: raise RuntimeError('no site URL set - enter https://yourteam.atlassian.net under Credentials')
    return base if base.startswith('http') else f'https://{base}'


def _jira_get(c, path, **params):
    r = requests.get(f'{_jira_base(c)}{path}', params=params, timeout=30,
                     auth=(_cfg(c).get('email') or '', c.get('Secret') or ''),
                     headers={'Accept': 'application/json'})
    if r.status_code == 401: raise RuntimeError('Jira said 401 - check the account email and API token')
    r.raise_for_status()
    return r.json()


def test_jira(store, c) -> str:
    if not c.get('Secret'): raise RuntimeError('no API token saved - create one at id.atlassian.com → Security → API tokens')
    me = _jira_get(c, '/rest/api/2/myself')
    _seed_source(store, c, _jira_base(c).split('//', 1)[-1])
    return f"authenticated as {me.get('displayName') or me.get('emailAddress')} - issues assigned to you flow in on the next sync"


def _jira_me(store, c) -> str:
    """The accountId this token acts as, cached - so the hub can tell its OWN comments from a
    person's and never answers itself. '' when Jira would not say; then nothing is treated as ours."""
    me = str(store.get_setting('jira_account_id') or '')
    if me: return me
    try: me = str((_jira_get(c, '/rest/api/2/myself') or {}).get('accountId') or '')
    except Exception as e:
        logger.warning(f'jira: could not read our own account ({e}) - own comments may read as a stranger')
        return ''
    if me: store.set_setting('jira_account_id', me, 'jira')
    return me


def _jira_ended(store, issue, base: str) -> bool:
    """True when this issue is RESOLVED and its task (if any) has been closed for it.

    Jira has no open/closed flag: every workflow names its own final column (Done, Shipped,
    Won't Fix), and the only thing common to all of them is statusCategory 'done'. The work is
    over, so the task leaves the work list instead of waiting for somebody to notice - and it
    says what ended it, because a task that closes itself silently is worse than one that stayed."""
    f = issue.get('fields') or {}
    if (((f.get('status') or {}).get('statusCategory') or {}).get('key') or '') != 'done': return False
    tid = store.task_for_conversation(base)
    t = store.get_task(tid) if tid else None
    if t and t.get('Status') not in ('done', 'dropped'):
        from .channels import close_upstream_ended
        where, key = (f.get('status') or {}).get('name') or 'Done', base.split(':', 1)[-1]
        # one issue of a batch settles its own line, as GitHub's does (channels._gh_ended) - not the whole task
        from . import batch
        if batch.is_batch(store, tid): batch.ended(store, tid, base, f'It was moved to {where} in Jira.'); return True
        said = (f'The Jira issue this task came from was moved to {where} '
                f'({key}), so there is nothing left to do here.')
        close_upstream_ended(store, tid, said)
        logger.info(f'jira: {base} is {where} - closed TQ-{tid:04d}')
    return True


def _jira_comments(store, c, issue, base: str, llm, file_only: bool) -> int:
    """The conversation ON a Jira issue, as messages on the issue's own conversation - which is
    what makes identity_route attach them to its task, re-judge them and rewrite a draft that is
    now behind. They ride inside the search the poll already made, so they cost no extra call.

    Ours and an app's are kept as history and never become work: Jira marks automation rules and
    add-ons accountType=app, and a release bot is not a person asking you for something."""
    from .channels import ingest_own_message
    from .ingest import ingest_message
    comments = ((issue.get('fields') or {}).get('comment') or {}).get('comments') or []
    me, n = _jira_me(store, c), 0
    for cm in comments:
        a, ext = cm.get('author') or {}, f"{base}:c{cm.get('id')}"
        if store.message_exists(ext): continue
        who = a.get('displayName') or 'Jira'
        msg = {'external_id': ext, 'channel': 'jira', 'conversation_id': base,
               'subject': f"Re: {base.split(':', 1)[-1]} {((issue.get('fields') or {}).get('summary') or '')}".strip(),
               'body': str(cm.get('body') or '')[:20000], 'from_name': who,
               'from_email': a.get('emailAddress'), 'sent_at': _stamp(cm.get('created')),
               'source_link': f"{_jira_base(c)}/browse/{base.split(':', 1)[-1]}",
               'source_name': _jira_base(c).split('//', 1)[-1], **author_meta('jira', a.get('accountId'), jira_member(a))}
        if (me and a.get('accountId') == me) or (a.get('accountType') or '') == 'app':
            n += ingest_own_message(store, msg, f'comment on {base} by {who} - history, not work')
            continue
        n += ingest_message(store, msg, llm=llm, file_only=file_only)['status'] != 'duplicate'
    return n


JIRA_FIELDS = 'summary,description,status,priority,reporter,updated,comment'


def _jira_cloud(c):
    host = urlsplit(_jira_base(c)).hostname or ''
    if host.endswith('.atlassian.net'): return True
    # A Cloud site can also be configured with a custom domain.
    info = _jira_get(c, '/rest/api/2/serverInfo')
    return str(info.get('deploymentType') or '').lower() == 'cloud'


def _jira_cloud_issues(c, start, end):
    params = {'maxResults': CAP, 'fields': JIRA_FIELDS,
              'jql': f'assignee = currentUser() AND updated >= {start} AND updated <= {end} ORDER BY updated ASC, key ASC'}
    seen = set()
    while True:
        page = _jira_get(c, '/rest/api/2/search/jql', **params)
        yield from page['issues']
        if page.get('isLast') is True: return
        token = page.get('nextPageToken')
        if token is None and 'isLast' not in page: return
        if not isinstance(token, str) or not token or token in seen:
            raise RuntimeError('Jira returned a missing or repeated page token')
        seen.add(token)
        params['nextPageToken'] = token


def _jira_issues(c, mins):
    # Inline comments keep context alongside each issue without an extra request.
    end = int(datetime.now().timestamp() * 1000)
    start = end - mins * 60000
    if _jira_cloud(c):
        yield from _jira_cloud_issues(c, start, end)
        return
    # Data Center: an edit can move an earlier issue out of the result set.
    # Always read the first remaining page, excluding keys already read at the inclusive lower bound.
    tied = set()
    while True:
        jql = f'assignee = currentUser() AND updated >= {start} AND updated <= {end}'
        if tied: jql += ' AND key NOT IN (' + ', '.join(json.dumps(k) for k in sorted(tied)) + ')'
        page = _jira_get(c, '/rest/api/2/search', maxResults=CAP,
                         jql=jql + ' ORDER BY updated ASC, key ASC',
                         fields=JIRA_FIELDS)
        issues = page['issues']
        if not issues:
            if page.get('total'): raise RuntimeError('Jira returned an empty page before the end')
            return
        yield from issues
        if 'total' in page:
            if len(issues) >= page['total']: return
        elif len(issues) < page.get('maxResults', CAP): return
        for issue in issues:
            updated = round(_iso(issue['fields']['updated']).timestamp() * 1000)
            if updated < start or updated > end or issue['key'] in tied:
                raise RuntimeError('Jira search did not advance within the poll window')
            if updated > start:
                start = updated
                tied.clear()
            tied.add(issue['key'])


def poll_jira(store, c, since, llm=None, file_only=False) -> int:
    from .ingest import ingest_tracker
    mins = max(2, int((datetime.now() - since).total_seconds() // 60) + 1)
    base, n = _jira_base(c), 0
    for i in _jira_issues(c, mins):
        f = i.get('fields') or {}
        rep = (f.get('reporter') or {})
        head = (f"[Jira {i['key']} - status {((f.get('status') or {}).get('name') or '?')}"
                f" · priority {((f.get('priority') or {}).get('name') or '?')} · assigned to you]")
        if _jira_ended(store, i, f"jira:{i['key']}"): continue
        n += _jira_comments(store, c, i, f"jira:{i['key']}", llm, file_only)
        # the head line rides INSIDE the hashed words on purpose: a status or priority flip is
        # a revision worth triaging, while a label or rank move never reaches the text at all
        n += ingest_tracker(store, file_only=file_only, msg={
            'external_id': f"jira:{i['key']}", 'channel': 'jira',
            'subject': f"{i['key']} {f.get('summary') or ''}".strip(),
            'body': f"{head}\n{str(f.get('description') or '(no description)')[:20000]}",
            'from_name': rep.get('displayName') or 'Jira', 'from_email': rep.get('emailAddress'),
            'conversation_id': f"jira:{i['key']}", 'sent_at': _stamp(f.get('updated')),
            'source_link': f"{base}/browse/{i['key']}", 'source_name': base.split('//', 1)[-1],
            **author_meta('jira', rep.get('accountId') or rep.get('key'), jira_member(rep))}, llm=llm)
    return n


# ── Asana ────────────────────────────────────────────────────────────────────────────────
def _asana_get(c, path, **params):
    rows, seen = [], set()
    while True:
        r = requests.get(f'https://app.asana.com/api/1.0{path}', params=params, timeout=30,
                         headers={'Authorization': f"Bearer {c.get('Secret') or ''}"})
        if r.status_code == 401: raise RuntimeError('Asana said 401 - check the Personal Access Token')
        r.raise_for_status()
        page = r.json()
        if path == '/users/me': return page['data']
        rows.extend(page['data'])
        if page.get('next_page') is None: return rows
        offset = page['next_page'].get('offset')
        if not offset or offset in seen: raise RuntimeError('Asana returned a missing or repeated page offset')
        seen.add(offset)
        params = {**params, 'offset': offset}


def test_asana(store, c) -> str:
    if not c.get('Secret'): raise RuntimeError('no token saved - create a Personal Access Token at app.asana.com/0/my-apps')
    me = _asana_get(c, '/users/me', opt_fields='name,workspaces.name')
    ws = (me.get('workspaces') or [])
    if not ws: raise RuntimeError('the token reaches no workspace')
    cfg = _cfg(c)
    if not cfg.get('workspace_gid'):     # remembered so the poller never guesses
        store.merge_connector_config(c['ConnectorId'], {'workspace_gid': ws[0]['gid']})
    _seed_source(store, c, ws[0].get('name') or 'Asana')
    return f"authenticated as {me.get('name')} in {ws[0].get('name')} - tasks assigned to you flow in on the next sync"


def poll_asana(store, c, since, llm=None, file_only=False) -> int:
    from .ingest import ingest_tracker
    gid = _cfg(c).get('workspace_gid')
    if not gid: raise RuntimeError('no workspace known yet - run Test on the Asana card once')
    rows = _asana_get(c, '/tasks', assignee='me', workspace=gid, completed_since='now', limit=CAP,
                      modified_since=since.astimezone(timezone.utc).isoformat(timespec='seconds'),
                      opt_fields='name,notes,modified_at,created_by.name,created_by.gid,permalink_url,memberships.project.name') or []
    n = 0
    for t in rows:
        if _stamp(t.get('modified_at')) < since.strftime('%Y-%m-%d %H:%M:%S'): continue
        proj = next((m['project']['name'] for m in (t.get('memberships') or []) if m.get('project')), None)
        n += ingest_tracker(store, file_only=file_only, msg={
            'external_id': f"asana:{t['gid']}", 'channel': 'asana',
            'subject': (t.get('name') or '').strip() or 'Asana task',
            'body': f"[Asana task{f' in {proj}' if proj else ''} - assigned to you]\n"
                    f"{str(t.get('notes') or '(no description)')[:20000]}",
            'from_name': ((t.get('created_by') or {}).get('name')) or 'Asana',
            'conversation_id': f"asana:{t['gid']}", 'sent_at': _stamp(t.get('modified_at')),
            'source_link': t.get('permalink_url'), 'source_name': proj or 'Asana', **author_meta('asana', (t.get('created_by') or {}).get('gid'), True)}, llm=llm)
    return n


# ── Monday.com ───────────────────────────────────────────────────────────────────────────
def _monday(c, query: str):
    r = requests.post('https://api.monday.com/v2', json={'query': query}, timeout=30,
                      headers={'Authorization': c.get('Secret') or '', 'API-Version': '2024-10'})
    if r.status_code == 401: raise RuntimeError('Monday said 401 - check the API token (admin → Developers → My access tokens)')
    r.raise_for_status()
    j = r.json()
    if j.get('errors'): raise RuntimeError(f"monday: {j['errors'][0].get('message') or j['errors']}")
    return j['data']


def test_monday(store, c) -> str:
    if not c.get('Secret'): raise RuntimeError('no API token saved - Monday: your avatar → Developers → My access tokens')
    me = _monday(c, '{ me { id name } }')['me']
    cfg = _cfg(c)
    if str(cfg.get('me_id') or '') != str(me['id']):     # who "assigned to you" means, kept local
        store.merge_connector_config(c['ConnectorId'], {'me_id': str(me['id'])})
    _seed_source(store, c, me.get('name') or 'Monday')
    return f"authenticated as {me.get('name')} - items assigned to you flow in on the next sync"


_MONDAY_PAGE = ('cursor items { id name updated_at url creator { id name } column_values { text type '
                '... on PeopleValue { persons_and_teams { id kind } } } }')


def _monday_items(c, page):
    seen = set()
    while page:
        yield from page['items']
        cursor = page.get('cursor')
        if not cursor: return
        if cursor in seen: raise RuntimeError('Monday returned a repeated page cursor')
        seen.add(cursor)
        query = '{ next_items_page (cursor: %s, limit: 50) { %s } }' % (json.dumps(cursor), _MONDAY_PAGE)
        page = _monday(c, query)['next_items_page']
        if not page: raise RuntimeError('Monday did not return the next item page')


def poll_monday(store, c, since, llm=None, file_only=False) -> int:
    """Monday has no 'my items' query, so the poll walks boards (the configured ids, or the
    most recently used) and keeps items whose People column names the owner."""
    from .ingest import ingest_tracker
    cfg = _cfg(c)
    me = str(cfg.get('me_id') or '')
    if not me: raise RuntimeError('who you are on Monday is not known yet - run Test on the card once')
    ids = [b.strip() for b in str(cfg.get('board_ids') or '').split(',') if b.strip()]
    scope = f'ids: [{", ".join(ids)}]' if ids else 'limit: 25, order_by: used_at'
    data = _monday(c, '{ boards (%s) { name items_page (limit: 50) { %s } } }' % (scope, _MONDAY_PAGE))
    n = 0
    for b in data.get('boards') or []:
        for it in _monday_items(c, b.get('items_page')):
            people = [str(p.get('id')) for cv in (it.get('column_values') or [])
                      for p in (cv.get('persons_and_teams') or []) if p.get('kind') != 'team']
            if me not in people: continue
            if _stamp(it.get('updated_at')) < since.strftime('%Y-%m-%d %H:%M:%S'): continue
            cols = ' · '.join(f"{cv.get('type')}: {cv['text']}" for cv in (it.get('column_values') or [])
                              if (cv.get('text') or '').strip())[:2000]
            n += ingest_tracker(store, file_only=file_only, msg={
                'external_id': f"monday:{it['id']}", 'channel': 'monday',
                'subject': (it.get('name') or '').strip() or 'Monday item',
                'body': f"[Monday item on board \"{b.get('name')}\" - assigned to you]\n{cols or '(no details)'}",
                'from_name': ((it.get('creator') or {}).get('name')) or 'Monday',
                'conversation_id': f"monday:{it['id']}", 'sent_at': _stamp(it.get('updated_at')),
                'source_link': it.get('url'), 'source_name': b.get('name') or 'Monday', **author_meta('monday', (it.get('creator') or {}).get('id'), True)}, llm=llm)
    return n


# ── ClickUp ──────────────────────────────────────────────────────────────────────────────
def _clickup(c, path, **params):
    # the personal token goes in raw - ClickUp is the one API here that does NOT want 'Bearer'
    r = requests.get(f'https://api.clickup.com/api/v2{path}', params=params, timeout=30,
                     headers={'Authorization': c.get('Secret') or ''})
    if r.status_code in (401, 403):
        raise RuntimeError(f'ClickUp said {r.status_code} - check the personal API token (Settings → Apps → API Token)')
    if r.status_code == 429: raise RuntimeError('ClickUp rate-limited the poll (100 requests/minute on the free plans) - it will catch up next sync')
    r.raise_for_status()
    return r.json()


def _cu_priority(p):
    """ClickUp returns priority as an object on tasks and a bare int on some payloads."""
    if isinstance(p, dict): return p.get('priority')
    return {1: 'urgent', 2: 'high', 3: 'normal', 4: 'low'}.get(p)


def _cu_ms(ms) -> str:
    """ClickUp's unix milliseconds (as a string) into a local wall-clock stamp."""
    try: return datetime.fromtimestamp(int(ms) / 1000).strftime('%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError): return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def test_clickup(store, c) -> str:
    if not c.get('Secret'): raise RuntimeError('no API token saved - ClickUp: Settings → Apps → API Token → Generate (it starts pk_)')
    me = _clickup(c, '/user').get('user') or {}
    teams = _clickup(c, '/team').get('teams') or []
    if not teams: raise RuntimeError('the token reaches no Workspace')
    cfg = _cfg(c)
    # remembered so the poller never guesses who "me" is or which Workspace to walk
    if str(cfg.get('user_id') or '') != str(me.get('id')) or not cfg.get('team_id'):
        store.merge_connector_config(c['ConnectorId'], {'user_id': str(me.get('id')), 'team_id': str(teams[0]['id'])})
    _seed_source(store, c, teams[0].get('name') or 'ClickUp')
    return (f"authenticated as {me.get('username') or me.get('email')} in {teams[0].get('name')} - "
            'tasks assigned to you flow in on the next sync')


def poll_clickup(store, c, since, llm=None, file_only=False) -> int:
    from .ingest import ingest_tracker
    cfg = _cfg(c)
    uid, tid = cfg.get('user_id'), cfg.get('team_id')
    if not (uid and tid): raise RuntimeError('no Workspace known yet - run Test on the ClickUp card once')
    # Keep the window fixed. Splitting a full result by update time avoids offset
    # pagination skipping older tasks when newer tasks close or leave the window.
    windows = [(int(since.timestamp() * 1000) + 1, int(datetime.now().timestamp() * 1000))]
    items = {}
    while windows:
        start, end = windows.pop()
        if start > end:
            continue
        result = _clickup(c, f'/team/{tid}/task', **{'assignees[]': uid, 'date_updated_gt': start - 1,
                          'date_updated_lt': end + 1, 'order_by': 'updated', 'reverse': 'true',
                          'subtasks': 'true', 'include_closed': 'false', 'page': 0})
        tasks = result['tasks']
        if len(tasks) < 100 or result.get('last_page') is True:
            items.update((task['id'], task) for task in tasks)
            continue
        if start == end:
            raise RuntimeError('ClickUp returned a full page for a single update timestamp')
        middle = (start + end) // 2
        windows.extend(((start, middle), (middle + 1, end)))
    n = 0
    for t in items.values():
        lst = ((t.get('list') or {}).get('name')) or 'ClickUp'
        pri = _cu_priority(t.get('priority'))
        due = t.get('due_date')
        head = (f"[ClickUp task in {lst} - status {((t.get('status') or {}).get('status') or '?')}"
                f"{f' · priority {pri}' if pri else ''}{f' · due {_cu_ms(due)[:10]}' if due else ''} · assigned to you]")
        title = ' '.join(x for x in (t.get('custom_id'), t.get('name')) if x).strip()
        n += ingest_tracker(store, file_only=file_only, msg={
            'external_id': f"clickup:{t['id']}", 'channel': 'clickup',
            'subject': title or 'ClickUp task',
            'body': f"{head}\n{str(t.get('description') or t.get('text_content') or '(no description)')[:20000]}",
            'from_name': ((t.get('creator') or {}).get('username')) or 'ClickUp',
            'from_email': ((t.get('creator') or {}).get('email')),
            'conversation_id': f"clickup:{t['id']}", 'sent_at': _cu_ms(t.get('date_updated')),
            'source_link': t.get('url'), 'source_name': lst, **author_meta('clickup', (t.get('creator') or {}).get('id'), True)}, llm=llm)
    return n


# ── Todoist ──────────────────────────────────────────────────────────────────────────────
# Todoist has no "updated since" filter on tasks, and no assignee on a personal list. So the
# poll asks a FILTER QUERY instead - what Todoist itself considers live - and lets ingest's
# external_id dedupe decide what is new. Default: due today or already overdue.
TODOIST_FILTER = '(today | overdue)'
_TD_PRIORITY = {4: 'urgent', 3: 'high', 2: 'medium', 1: None}      # 4 is p1 in the UI, 1 is p4


def _todoist(c, path, **params):
    r = requests.get(f'https://api.todoist.com/api/v1{path}', params=params, timeout=30,
                     headers={'Authorization': f"Bearer {c.get('Secret') or ''}"})
    if r.status_code in (401, 403):
        raise RuntimeError(f'Todoist said {r.status_code} - check the API token (avatar → Settings → Integrations → Developer)')
    if r.status_code == 429: raise RuntimeError('Todoist rate-limited the poll - it will catch up next sync')
    r.raise_for_status()
    return r.json()


def test_todoist(store, c) -> str:
    if not c.get('Secret'): raise RuntimeError('no API token saved - Todoist: avatar → Settings → Integrations → Developer → API token')
    me = _todoist(c, '/user')
    _seed_source(store, c, me.get('full_name') or me.get('email') or 'Todoist')
    q = _cfg(c).get('filter') or TODOIST_FILTER
    return f"authenticated as {me.get('full_name') or me.get('email')} - tasks matching {q} flow in on the next sync"


def poll_todoist(store, c, since, llm=None, file_only=False) -> int:
    from .ingest import ingest_tracker
    q = (_cfg(c).get('filter') or TODOIST_FILTER).strip()
    j = _todoist(c, '/tasks/filter', query=q, limit=CAP)
    n = 0
    for t in (j.get('results') or [])[:CAP]:
        due = t.get('due') or {}
        when = due.get('date') or due.get('string')
        pri = _TD_PRIORITY.get(t.get('priority'))
        head = (f"[Todoist task{f' · priority {pri}' if pri else ''}"
                f"{f' · due {when}' if when else ''} · matched {q}]")
        n += ingest_tracker(store, file_only=file_only, msg={
            'external_id': f"todoist:{t['id']}", 'channel': 'todoist',
            'subject': (t.get('content') or '').strip() or 'Todoist task',
            'body': f"{head}\n{str(t.get('description') or '(no description)')[:20000]}",
            'from_name': 'Todoist', 'conversation_id': f"todoist:{t['id']}",
            'sent_at': _stamp(t.get('updated_at') or t.get('added_at')),
            # v1 dropped the task's own url field; this is the documented deep link
            'source_link': f"https://app.todoist.com/app/task/{t['id']}",
            'source_name': 'Todoist', **author_meta('todoist', t.get('added_by_uid') or t.get('user_id'), True)}, llm=llm)
    return n


TESTS = {'jira': test_jira, 'asana': test_asana, 'monday': test_monday,
         'clickup': test_clickup, 'todoist': test_todoist}
POLLS = {'jira': poll_jira, 'asana': poll_asana, 'monday': poll_monday,
         'clickup': poll_clickup, 'todoist': poll_todoist}

def test(store, c) -> str: return TESTS[c['Type']](store, c)

def poll(store, c, since, llm=None, file_only=False) -> int:
    try:
        return POLLS[c['Type']](store, c, since, llm, file_only)
    except requests.RequestException as e:
        raise RuntimeError(f"{c['Type']} poll failed: {e}") from e
