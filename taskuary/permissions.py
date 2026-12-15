"""Owner-selected permissions shared by the agent gates. Only structured, known targets qualify."""
from contextvars import ContextVar
import hashlib
import hmac
import json
from urllib.parse import urlsplit

SETTING = 'agent_permissions'
# A standing grant must be revocable even on the task where it was issued.
# Don't also keep a second, task-local approval for that same press.
SAVING = ContextVar('saving_agent_permission', default=False)
LABELS = {'speaks': 'Send or publish', 'deletes': 'Delete'}


# Only typed operations with a known destination. Arbitrary scripts, payments, database
# statements and generic API requests cannot be scoped by the name of the connection.
CONNECTOR_ACTIONS = {
    'smb_write', 'smb_move', 'sftp_put', 'sftp_move', 'sharepoint_save', 'onedrive_save',
    'github_issue', 'github_close', 'zoho_invoice_draft', 'clockify_write',
    'linkedin_post', 'bluesky_post', 'mastodon_post', 'reddit_post', 'x_post',
    *(f'{system}_{op}' for system in ('jira', 'linear', 'monday') for op in ('comment', 'move', 'assign', 'close')),
}


def connector(t, conn, cfg):
    if t not in CONNECTOR_ACTIONS or not conn.get('ConnectorId'): return None
    repo = cfg.get('repo') if t.startswith('github_') else ''
    if t.startswith('github_') and (not isinstance(repo, str) or not repo.strip()): return None
    return ['connector', t, str(conn['ConnectorId']), conn.get('Name') or conn.get('Type') or t, repo]


def control(surface, target, verb, ctl, verdict):
    """Keep the application or HTTPS origin and named control. Never persist form values or command text."""
    kind = verdict.get('kind')
    if kind not in LABELS or verdict.get('pays') or verb not in ('click', 'dblclick', 'press'): return None
    if surface == 'browser':
        try:
            url = urlsplit(target)
            if url.scheme != 'https' or not url.hostname or url.username or url.password: return None
            target = 'https://' + url.hostname + (f':{url.port}' if url.port and url.port != 443 else '')
        except ValueError: return None
    elif surface != 'desktop' or not target or target == 'the app': return None
    name, role = ctl.get('name'), ctl.get('role')
    if not name or not role: return None
    return [surface, kind, target, verb, role, name]


def scope(act, cwd):
    if act.get('kind') in ('pay', 'cli_safety_ask', 'unknown'): return None
    if act.get('permission'): return act['permission']
    # Only an ordinary push to one verified origin, never a force push, arbitrary URL or changed directory.
    if act.get('kind') == 'ship' and act.get('tool') == 'git' and act.get('to') == '' and cwd and not act.get('moved'):
        from . import shellgate
        refs = act.get('refs') or []
        if len(refs) != 1 or str(refs[0]).startswith(('+', ':')) or act.get('flags'): return None
        try: destinations = set(shellgate._remote(cwd, push=True))
        except Exception: return None  # No verified origin, so no standing permission.
        if len(destinations) == 1:
            host, repo = destinations.pop()
            if host in shellgate.HOSTS and repo: return ['git', 'push', host, repo]
    return None


def label(s):
    if s[0] == 'connector':
        return f"{s[1].replace('_', ' ')} on {s[3]} (connection {s[2]})" + (f' in {s[4]}' if s[4] else '')
    if s[0] == 'tool': return f'Run {s[3]} on {s[2]} from {s[1]} with any arguments'
    if s[0] == 'git': return f'Push to {s[2]}/{s[3]} (all branches)'
    return f'{LABELS[s[1]]} via {s[5]} ({s[4]}) in {s[2]} ({s[0]})'


def key(s):
    return hashlib.sha256(json.dumps(s).encode()).hexdigest()


def offer(store, tid, todo, cwd=''):
    from . import gate, presspolicy
    if not str(tid or '').isdigit() or not todo or not (s := scope(todo[0], cwd)) or any(scope(a, cwd) != s for a in todo[1:]): return {}
    if gate.theirs(store, tid): return {}
    return {'permission_offer': {'scope': s, 'label': label(s), 'signature': presspolicy._seal(tid, [key(s)], 'offer', 0)}}


def verified(store, tid, p):
    from . import gate, presspolicy
    o = p.get('permission_offer') or {}
    if not isinstance(o, dict): return None
    s = o.get('scope')
    if not isinstance(s, list) or not s or not str(tid or '').isdigit() or p.get('pays') or gate.theirs(store, tid): return None
    actions = {'git': 'shell_act', 'browser': 'browser_act', 'desktop': 'desktop_act', 'connector': 'run_tool', 'tool': 'outside_tool'}
    if not isinstance(s[0], str) or actions.get(s[0]) != p.get('action'): return None
    if not hmac.compare_digest(str(o.get('signature', '')).encode(), presspolicy._seal(tid, [key(s)], 'offer', 0).encode()): return None
    if s[0] == 'connector' and connector(p.get('type'), store.get_connector(int(s[2])) or {}, p) != s: return None
    if s[0] == 'connector' and str(p.get('connector_id')) != s[2]: return None
    if s[0] == 'tool' and s[1:4] != [p.get('cli'), p.get('server'), p.get('tool')]: return None
    return s if label(s) == o.get('label') else None


def saved(store):
    from . import presspolicy
    try: rows = json.loads(store.get_setting(SETTING) or '{}')
    except (AttributeError, ValueError, TypeError): return {}
    if not isinstance(rows, dict): return {}
    return {k: r for k, r in rows.items() if isinstance(r, dict) and key(r.get('scope')) == k
            and hmac.compare_digest(str(r.get('signature', '')).encode(), presspolicy._seal(0, [k], 'allowed', 0).encode())}


def allows(store, tid, todo, cwd):
    from . import gate
    rows = saved(store)
    return bool(rows and str(tid or '').isdigit() and todo and all((s := scope(a, cwd)) and key(s) in rows for a in todo) and not gate.theirs(store, tid))


def save(store, s, actor):
    from . import presspolicy
    rows, k = saved(store), key(s)
    rows[k] = {'scope': s, 'signature': presspolicy._seal(0, [k], 'allowed', 0)}
    store.set_setting(SETTING, json.dumps(rows), actor)
    store.audit('setting', 0, 'permission_saved', actor, detail={'scope': s})
    return True


def listing(store):
    return [{'kind': 'agent_permission', 'key': {'id': k}, 'label': label(r['scope']), 'via': 'Always allowed across tasks'}
            for k, r in saved(store).items()]


def revoke(store, body, actor):
    with store.one_write():
        rows, k = saved(store), body.get('id')
        if k not in rows: return False
        del rows[k]
        store.set_setting(SETTING, json.dumps(rows), actor)
        store.audit('setting', 0, 'permission_revoked', actor, detail={'id': k})
        return True
