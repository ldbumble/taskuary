"""Minimal GitHub helpers (optional): a fine-grained PAT is all the config."""
import json, os, re

import requests
from loguru import logger

GH = os.environ.get('TASKUARY_GITHUB_API') or 'https://api.github.com'     # ...another only for a recorded walk's stand-in GitHub
def _h(tok): return {'Authorization': f'Bearer {tok}', 'Accept': 'application/vnd.github+json',
                     'X-GitHub-Api-Version': '2022-11-28'}


# ── GITHUB'S NO, IN WORDS ─────────────────────────────────────────────────────────────────
# A refused merge reached the owner as "403 Client Error: Forbidden for url: https://api.github.com/..." (2026-09-29).
# GitHub says exactly what was missing - `x-accepted-github-permissions: contents=write` - and nothing read it.
PERMS = {'contents': 'Contents', 'pull_requests': 'Pull requests', 'issues': 'Issues', 'actions': 'Actions',
         'workflows': 'Workflows', 'administration': 'Administration', 'checks': 'Checks'}
WHERE = 'github.com - Settings - Developer settings - Personal access tokens'


class Refused(RuntimeError):
    """GitHub said no. `needs` names the token permission when that was the reason ("Contents: write") - a token's
    grant, not a state of the pull request, so no agent can fix it and a retry repeats it. `ways`: every grant set GitHub
    accepts for the act - the header names what the ENDPOINT takes, never which one this token lacks."""
    def __init__(self, msg: str, status: int = 0, needs: str = '', ways=()):
        super().__init__(msg); self.status, self.needs, self.ways = status, needs, list(ways)


def ways_of(r) -> list:
    """'contents=write; contents=write,workflows=write' -> ['Contents: write', 'Contents: write, Workflows: write']: each way GitHub accepts."""
    return [w for alt in str(r.headers.get('x-accepted-github-permissions') or '').split(';')
            if (w := ', '.join(f"{PERMS.get(k.strip(), k.strip().replace('_', ' ').capitalize())}: {v.strip()}" for k, _, v in
                                (p.strip().partition('=') for p in alt.split(',') if '=' in p)))]
def needs_of(r) -> str: return ' or '.join(ways_of(r))


def _ok(r, what: str):
    """The response when GitHub said yes; otherwise Refused, saying what the owner can do about it."""
    if getattr(r, 'ok', True) and int(getattr(r, 'status_code', 200) or 200) < 400: return r
    try: why = str(r.json().get('message') or '')
    except ValueError: why = r.text[:200]
    ways = ways_of(r) if r.status_code == 403 else []
    needs = ' or '.join(ways)
    if r.status_code == 401: msg = f'GitHub refused the token (expired or revoked) - paste a new one on the GitHub connection'
    elif needs and 'not accessible' in why.lower():
        # ...what GitHub accepts for this act, not proof of what the token lacks: an act on another account's fork is refused to a
        # token that holds every grant here (a fine-grained token reaches only its owner's repositories)
        msg = (f'GitHub would not {what}: {why}. It accepts a token with {needs} for this - '
               f'if this token lacks that on the repository it acts on, add it ({WHERE})')
    elif r.status_code == 404: msg = f'GitHub cannot see that with this token - it may be private to the token, or gone'
    else: msg = f'GitHub would not {what}: {why or r.status_code}'
    raise Refused(msg, r.status_code, needs, ways)


# WHAT THIS TOKEN MAY DO HERE. The role GET /repos reports is the USER's - a fine-grained token with none of the grants
# still reads "admin", and the card offered a Close out that could only 403. GitHub has no endpoint that lists a token's
# grants, so each is asked with a request that CANNOT succeed: a branch at a commit that does not exist, a pull request
# between branches that do not exist, an issue with no title, a re-run of run 0. Missing the grant is a 403 naming it;
# having it is the validation error (422) or a 404 - nothing is ever created.
GRANT_PROBES = (('contents', 'post', '/git/refs', {'ref': 'refs/heads/taskuary-permission-probe', 'sha': '0' * 40}),
                ('pull_requests', 'post', '/pulls', {'head': 'taskuary-probe-none-0', 'base': 'taskuary-probe-none-1', 'title': ''}),
                ('issues', 'post', '/issues', {}),
                ('actions', 'post', '/actions/runs/0/rerun-failed-jobs', None))
GRANT_TTL = 900
_GRANTS: dict = {}               # (token hash, repo) -> (at, {perm: bool})


def _gkey(tok, repo):
    import hashlib
    return hashlib.sha256(str(tok or '').encode()).hexdigest()[:16], str(repo or '').lower()


def grants(tok, repo, fresh: bool = False, probe: bool = True) -> dict:
    """{perm: True|False} for this token on this repo - False only where GitHub said so (a 403 naming it). Cached per
    token and repo; a new token is a new key, so pasting one is re-read at once. A probe that errors is left True -
    GitHub still decides at the act, and its refusal is then remembered (learn). `probe=False`: only what is already known - a
    reading that must send nothing (ghcloseout.assess); {} when nothing is, and GitHub decides at the act."""
    import time
    k = _gkey(tok, repo)
    at, got = _GRANTS.get(k, (0, None))
    if got is not None and not fresh and time.time() - at < GRANT_TTL: return dict(got)
    if not probe: return {}
    out = {}
    for perm, method, path, body in GRANT_PROBES:
        try:
            r = requests.request(method, f'{GH}/repos/{repo}{path}', headers=_h(tok), json=body, timeout=15)
            out[perm] = not (r.status_code == 403 and 'not accessible' in r.text.lower())
        except requests.RequestException as e:
            logger.debug(f'github: the {perm} probe on {repo} did not answer - {e}'); out[perm] = True
    _GRANTS[k] = (time.time(), out)
    return dict(out)


def learn(tok, repo, err, cross: bool = False):
    """A real act GitHub refused for a missing grant: remember it, so the next card does not offer it again - only where the refusal
    can only mean this token lacks this one grant on `repo`: one way accepted, of one grant, on an act on `repo` itself. `cross`: the
    act reached another repository (a fork's branch), so its refusal says nothing about `repo`'s grants."""
    import time
    if cross or not isinstance(err, Refused) or len(getattr(err, 'ways', None) or ()) != 1 or ',' in err.ways[0]: return
    perm = next((k for k, w in PERMS.items() if err.ways[0] == w + ': write'), None)
    if not perm: return
    k = _gkey(tok, repo)
    at, got = _GRANTS.get(k, (time.time(), {}))
    _GRANTS[k] = (at, {**(got or {}), perm: False})

# Markdown and HTML both, because an issue template uses whichever the writer's editor produced:
# ![shot](https://github.com/user-attachments/assets/<uuid>) or <img src="..." />. Only the hosts
# GitHub itself serves attachments from - an issue body is a stranger's text on a public repo, and
# following an arbitrary URL out of it is an SSRF with extra steps.
_IMG_MD = re.compile(r'!\[[^\]]*\]\((https?://[^\s)]+)\)')
_IMG_TAG = re.compile(r'<img\b[^>]*?\bsrc\s*=\s*["\']([^"\']+)["\']', re.I)
# Matched on the PARSED url - host exact, https only - because the fetch carries the owner's token:
# a url that only contains one of these somewhere (`evil.example/?github.com/user-attachments/`)
# handed that token to whoever served it (audit 2026-10-14).
_IMG_HOSTS = {'github.com': '/user-attachments/', 'user-images.githubusercontent.com': '/',
              'private-user-images.githubusercontent.com': '/', 'raw.githubusercontent.com': '/'}


def _gh_image(url: str) -> bool:
    from urllib.parse import urlsplit
    try: u = urlsplit(url)
    except ValueError: return False
    pre = _IMG_HOSTS.get((u.hostname or '').lower())
    return u.scheme == 'https' and not u.username and pre is not None and u.path.startswith(pre)


def body_images(tok, body: str, cap: int = 4, max_bytes: int = 5_000_000) -> list:
    """[(media_type, base64)] for the pictures embedded in an issue or PR body.

    A bug report's whole content is often the screenshot: the template's own headings come through
    empty and the words are in the image. Triage read the empty text and filed it as informational
    (the owner, 2026-09-04: "when you triage github issues you have to read the image"). Mail has
    solved this since Graph hands attachments over inline - see channels.images_for_triage, whose
    docstring is about the same failure - and this is the GitHub end of it.
    """
    import base64
    seen, out = set(), []
    for rx in (_IMG_MD, _IMG_TAG):
        for url in rx.findall(body or ''):
            if len(out) >= cap: return out
            if url in seen or not _gh_image(url): continue
            seen.add(url)
            try:
                r = requests.get(url, headers={'Authorization': f'Bearer {tok}'} if tok else {},
                                 timeout=20, stream=True)
                if r.status_code != 200: continue
                ct = str(r.headers.get('Content-Type') or '').split(';')[0].lower()
                if not ct.startswith('image/') or ct in ('image/svg+xml',): continue
                raw = r.raw.read(max_bytes + 1, decode_content=True) or b''
                if not raw or len(raw) > max_bytes: continue
                out.append((ct, base64.b64encode(raw).decode()))
            except Exception as e:
                logger.debug(f'github: could not read the image on an item - {e}')
    return out


def create_issue(tok, repo, title, body, labels=None):
    r = _ok(requests.post(f'{GH}/repos/{repo}/issues', headers=_h(tok), timeout=20,
                          json={'title': title, 'body': body, **({'labels': list(labels)} if labels else {})}), 'open an issue')
    j = r.json()
    return {'number': j['number'], 'url': j['html_url']}


# A NEW ISSUE, ON THE OWNER'S PRESS (the owner, 2026-11-06): the agent sets it up - repository, title, body, labels if any - and the
# card in the turn shows it with Create issue (connectorcatalog `actions`); nothing is filed before the press. Everyone watching the
# repository is told of a new issue, so an agent's call waits for that press (scopes.REACHES) - on a repository he trusts it runs (scopes.CODE_HOST).
# ...owner/name, GitHub's own shapes: it goes into the API path with the owner's token, so `..` is never a name
REPO = re.compile(r'^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/(?!\.\.?$)[A-Za-z0-9_.-]{1,100}$')
def issue_labels(v) -> list:
    "`labels` as an agent writes them - a list, or one line split at commas - each trimmed, none empty, at most ten."
    xs = v if isinstance(v, (list, tuple)) else str(v or '').split(',')
    return [s for s in (str(x).strip() for x in xs) if s][:10]

def issue_check(p: dict) -> str:
    "'' when a new issue is whole, else what is missing - asked at the proposal and again at the press."
    repo = str(p.get('repo') or '').strip()
    if not repo: return 'github_issue needs `repo` - owner/name'
    if not REPO.match(repo): return f'{repo!r} is not a repository - write it owner/name'
    if not str(p.get('title') or '').strip(): return 'github_issue needs a `title`'
    return ''

def run_github_issue(cfg):
    """GitHub: open an issue - {repo: owner/name, title, body, labels (optional)}. Reaches people: everyone watching the repository
    is told, so an agent's call waits for the owner's Create issue unless he trusts the repository."""
    if why := issue_check(cfg): raise RuntimeError(why)
    if not cfg.get('token'): raise RuntimeError('the GitHub connection has no token saved - paste one under Connections')
    repo, title = str(cfg['repo']).strip(), ' '.join(str(cfg['title']).split())[:256]
    out = create_issue(cfg['token'], repo, title, str(cfg.get('body') or ''), issue_labels(cfg.get('labels')))
    return {'headline': f"opened {repo}#{out['number']}", 'rows': [{'repo': repo, 'number': out['number'], 'title': title, 'url': out['url']}]}


# A REPOSITORY'S ISSUES, READ - AND ONE CLOSED ON THE OWNER'S PRESS (the owner, 2026-11-16: "go through all issues on a GitHub repo and close all
# that don't matter"): the agent reads the open issues, judges them, and sets up the ones to close - many at once, one bulk card (bulkcard.py)
def run_github_issues(cfg):
    """GitHub: a repository's open issues, newest activity first - {repo: owner/name, limit (default 100, at most 500), number (one issue, its
    body whole)}. Read-only."""
    repo = str(cfg.get('repo') or '').strip()
    if not REPO.match(repo): raise RuntimeError('github_issues needs `repo` - owner/name')
    if not cfg.get('token'): raise RuntimeError('the GitHub connection has no token saved - paste one under Connections')
    if n := str(cfg.get('number') or '').strip().lstrip('#'):
        if not n.isdigit(): raise RuntimeError(f'github_issues `number` is an issue number, not {n!r}')
        x = _ok(requests.get(f'{GH}/repos/{repo}/issues/{n}', headers=_h(cfg['token']), timeout=20), f'read #{n}').json()
        return f"{repo}#{n}", json.dumps({**_row(x), 'body': str(x.get('body') or ''), 'url': x.get('html_url')}, default=str)
    lim = str(cfg.get('limit') or 100).strip().lower()
    if lim != 'all' and not lim.isdigit(): raise RuntimeError(f'github_issues `limit` is a number of issues (at most 500), not {lim!r}')
    want, out, page = min(500 if lim == 'all' else max(1, int(lim)), 500), [], 1
    while len(out) < want:
        r = _ok(requests.get(f'{GH}/repos/{repo}/issues', headers=_h(cfg['token']), params={'state': 'open', 'per_page': 100, 'page': page, 'sort': 'updated'},
                             timeout=20), 'list the issues')
        got = [x for x in r.json() if 'pull_request' not in x]
        out += [{**_row(x), 'body': _gist(x, repo)} for x in got]
        if len(r.json()) < 100: break
        page += 1
    from .reports import rows_out
    # (headline, body), saying so when the list was cut - and how to see more: this tool's own `limit`, not a source's "max rows"
    return rows_out(out[:want + 1], want, 'issues', how='call again with a larger `limit` (at most 500)' if want < 500 else 'close some first')

def _row(x: dict) -> dict:
    return {'number': x['number'], 'title': x.get('title'), 'labels': ', '.join(l.get('name', '') for l in x.get('labels') or []),
            'comments': x.get('comments'), 'updated': x.get('updated_at'), 'author': (x.get('user') or {}).get('login')}

def _gist(x: dict, repo: str, n: int = 300) -> str:
    "An issue's body on one line, its first `n` characters - cut silently, a long report read as its first paragraph and nothing said."
    t = ' '.join(str(x.get('body') or '').split())
    return t if len(t) <= n else f"{t[:n]}…[cut at {n} of {len(t):,} characters - the whole: github_issues with repo={repo} number={x['number']}]"

def run_github_repos(cfg):
    """GitHub: the repositories the card's token reaches, most recently pushed first - {}. Read-only."""
    if not cfg.get('token'): raise RuntimeError('the GitHub connection has no token saved - paste one under Connections')
    rows = list_accessible_repos(cfg['token'])
    return {'headline': f"{len(rows)} repositories", 'rows': rows}

def run_github_branches(cfg):
    """GitHub: a repository's branches, each with its head commit - {repo: owner/name}. Read-only."""
    repo = str(cfg.get('repo') or '').strip()
    if not REPO.match(repo): raise RuntimeError('github_branches needs `repo` - owner/name')
    if not cfg.get('token'): raise RuntimeError('the GitHub connection has no token saved - paste one under Connections')
    main = repo_info(cfg['token'], repo).get('default_branch')
    rows = [{'name': b.get('name'), 'sha': (b.get('commit') or {}).get('sha'), 'default': b.get('name') == main, 'protected': bool(b.get('protected'))}
            for b in _pages(cfg['token'], f'/repos/{repo}/branches')]
    return {'headline': f"{len(rows)} branches on {repo}", 'rows': rows}

def run_github_close(cfg):
    """GitHub: close one issue - {repo: owner/name, number, comment (optional, said on it after the close), reason: completed|not_planned}.
    Everyone watching the issue is told, so an agent's call waits for the owner's Close issue unless he trusts the repository."""
    repo, n = str(cfg.get('repo') or '').strip(), cfg.get('number')
    if not REPO.match(repo): raise RuntimeError('github_close needs `repo` - owner/name')
    if not str(n or '').isdigit(): raise RuntimeError('github_close needs the issue `number`')
    if not cfg.get('token'): raise RuntimeError('the GitHub connection has no token saved - paste one under Connections')
    reason = 'not_planned' if str(cfg.get('reason') or '').strip() in ('not_planned', 'not planned') else 'completed'
    _ok(requests.patch(f'{GH}/repos/{repo}/issues/{n}', headers=_h(cfg['token']), json={'state': 'closed', 'state_reason': reason}, timeout=20), f'close #{n}')
    if str(cfg.get('comment') or '').strip(): comment_issue(cfg['token'], repo, n, str(cfg['comment']))
    return {'headline': f'closed {repo}#{n}', 'rows': [{'repo': repo, 'number': int(n), 'reason': reason}]}


def comment_issue(tok, repo, number, body):
    """One comment on an issue or PR - how a Taskuary reply reaches a GitHub author."""
    r = _ok(requests.post(f'{GH}/repos/{repo}/issues/{number}/comments', headers=_h(tok), json={'body': body}, timeout=20),
            f'comment on #{number}')
    return said(r.json(), 'html_url', f'the comment on #{number}')


def said(j: dict, key: str, what: str):
    "`key` of GitHub's own answer to an act - what it now holds, read back - or a RuntimeError where it did not confirm `what`."
    if not (v := (j or {}).get(key)): raise RuntimeError(f'GitHub did not confirm {what}: {(j or {}).get("message") or "its answer named nothing"} - look on GitHub before trying again')
    return v


def close_issue(tok, repo, number, comment=None):
    # the close first: a comment that landed before a refused close was posted AGAIN by the retry
    j = _ok(requests.patch(f'{GH}/repos/{repo}/issues/{number}', headers=_h(tok), json={'state': 'closed'}, timeout=20), f'close #{number}').json()
    said({**j, 'closed': j.get('state') == 'closed'}, 'closed', f'#{number} closed')
    if comment: comment_issue(tok, repo, number, comment)
    return j.get('html_url') or ''

def open_pr(tok, repo, head, base, title, body, draft=True):
    """A DRAFT pull request by default: a branch pushed for review is not a merge request
    yet - it merges only on the owner's yes (merge_pr). 422 with 'already exists' comes back
    as the existing PR instead of an error - opening twice is a retry, not a mistake."""
    r = requests.post(f'{GH}/repos/{repo}/pulls', headers=_h(tok), timeout=20,
                      json={'title': title, 'body': body, 'head': head, 'base': base, 'draft': draft})
    if r.status_code == 422 and 'already exist' in r.text:
        ex = list_prs(tok, repo, head=head)
        if ex: return ex[0]
    _ok(r, 'open a pull request')
    j = r.json()
    return {'number': j['number'], 'url': j['html_url'], 'head': head, 'base': base, 'state': j['state'], 'sha': (j.get('head') or {}).get('sha')}


def list_prs(tok, repo, head=None, state='open'):
    params = {'state': state, 'per_page': 20}
    if head: params['head'] = f"{repo.split('/')[0]}:{head}"
    r = requests.get(f'{GH}/repos/{repo}/pulls', headers=_h(tok), params=params, timeout=20)
    r.raise_for_status()
    return [{'number': x['number'], 'url': x['html_url'], 'head': x['head']['ref'],
             'base': x['base']['ref'], 'state': x['state'], 'sha': x['head']['sha'],
             'draft': x.get('draft'), 'title': x.get('title')} for x in r.json()]


def pr(tok, repo, number):
    r = _ok(requests.get(f'{GH}/repos/{repo}/pulls/{number}', headers=_h(tok), timeout=20), f'read #{number}')
    j = r.json()
    # mergeable_state is GitHub's verdict on THIS repo's rules for THIS pull request - clean, unstable (a check it does not
    # require is red), blocked (a required check, review or rule), behind (must be up to date), dirty (conflicts), draft,
    # or unknown while GitHub is still computing it. The close-out reads it instead of guessing at each repo's protection.
    return {'number': j['number'], 'url': j['html_url'], 'head': j['head']['ref'],
            'sha': j['head']['sha'], 'state': j['state'], 'draft': j.get('draft'), 'title': j.get('title') or '', 'body': j.get('body') or '',
            'merged': j.get('merged'), 'mergeable': j.get('mergeable'), 'node_id': j.get('node_id'),
            'mergeable_state': j.get('mergeable_state') or 'unknown', 'base': (j.get('base') or {}).get('ref'),
            'maintainer_can_modify': bool(j.get('maintainer_can_modify')),
            'same_repo': ((j.get('head') or {}).get('repo') or {}).get('full_name') == ((j.get('base') or {}).get('repo') or {}).get('full_name')}


def pr_commits(tok, repo, number) -> list:
    """[(sha, author login)] of a pull request, oldest first - who pushed what after a given head (batch.head_ok)."""
    r = _ok(requests.get(f'{GH}/repos/{repo}/pulls/{number}/commits', headers=_h(tok), params={'per_page': 100}, timeout=20),
            f'read #{number} commits')
    return [(c['sha'], ((c.get('author') or {}).get('login') or '')) for c in r.json()]


def holds(tok, repo, head: str, sha: str) -> bool:
    "Is commit `sha` in the history of `head` - what a merge of `head` brings in with it?"
    r = _ok(requests.get(f'{GH}/repos/{repo}/compare/{sha}...{head}', headers=_h(tok), params={'per_page': 1}, timeout=20), f'compare {sha[:7]} with {head[:7]}')
    return r.json().get('status') in ('ahead', 'identical')


def repo_info(tok, repo) -> dict:
    """What this repository allows and what the token may do in it: the merge methods its settings permit, and the
    token's own role (`permissions`: admin / maintain / push / triage / pull)."""
    r = _ok(requests.get(f'{GH}/repos/{repo}', headers=_h(tok), timeout=20), f'read {repo}')
    j = r.json()
    return {'methods': [m for m, k in (('squash', 'allow_squash_merge'), ('merge', 'allow_merge_commit'), ('rebase', 'allow_rebase_merge'))
                        if j.get(k, True)],
            'permissions': j.get('permissions') or {}, 'default_branch': j.get('default_branch'), 'private': bool(j.get('private'))}


def update_branch(tok, repo, number, expected_sha=None) -> str:
    """GitHub's own "Update branch": merges the base into the pull request, so its checks run fresh against today's base."""
    r = requests.put(f'{GH}/repos/{repo}/pulls/{number}/update-branch', headers=_h(tok), timeout=30,
                     json={'expected_head_sha': expected_sha} if expected_sha else {})
    _ok(r, f'update #{number}')
    return (r.json() or {}).get('message') or 'Updating the branch'


def rerun_failed(tok, repo, sha) -> int:
    """Re-run the failed jobs of every Actions run on this commit; the number of runs asked. Checks from other CI
    systems cannot be re-run from here."""
    r = _ok(requests.get(f'{GH}/repos/{repo}/actions/runs', headers=_h(tok), params={'head_sha': sha, 'per_page': 50}, timeout=20),
            'read the checks')
    n = 0
    for run in r.json().get('workflow_runs') or []:
        if run.get('conclusion') not in ('failure', 'timed_out', 'cancelled'): continue
        x = requests.post(f"{GH}/repos/{repo}/actions/runs/{run['id']}/rerun-failed-jobs", headers=_h(tok), timeout=20)
        _ok(x, 're-run checks'); n += 1
    return n


def merge_pr(tok, repo, number, sha, title=None, message=None, method='squash', p=None) -> str:
    """Merge a pull request - only ever from the owner's approved close-out (proposals 'merge_pr').
    GitHub refuses to merge a draft, so it is marked ready first. `sha` pins the head that was
    reviewed: a commit pushed after the owner looked is a 409, never a silent merge."""
    p = p or pr(tok, repo, number)
    if p.get('draft'):
        q = 'mutation($id:ID!){markPullRequestReadyForReview(input:{pullRequestId:$id}){pullRequest{isDraft}}}'
        r = _ok(requests.post(f'{GH}/graphql', headers=_h(tok), json={'query': q, 'variables': {'id': p['node_id']}}, timeout=20),
                f'mark #{number} ready for review')
        if r.json().get('errors'): raise RuntimeError(f"GitHub would not mark #{number} ready: {r.json()['errors'][0].get('message')}")
    body = {'merge_method': method, 'sha': sha, **({'commit_title': title} if title else {}), **({'commit_message': message} if message else {})}
    r = requests.put(f'{GH}/repos/{repo}/pulls/{number}/merge', headers=_h(tok), json=body, timeout=30)
    if r.status_code in (405, 409, 422):
        try: why = r.json().get('message')
        except ValueError: why = ''
        raise Refused(f"GitHub refused to merge #{number}: {why or r.text[:200]}", r.status_code)
    j = _ok(r, f'merge #{number}').json()
    return said({**j, 'sha': j.get('merged') and j.get('sha')}, 'sha', f'#{number} merged')


def close_pr(tok, repo, number):
    """Close a pull request WITHOUT merging it - the close-out's other answer (proposals.close_pr)."""
    j = _ok(requests.patch(f'{GH}/repos/{repo}/pulls/{number}', headers=_h(tok), json={'state': 'closed'}, timeout=20), f'close #{number}').json()
    said({**j, 'closed': j.get('state') == 'closed'}, 'closed', f'#{number} closed')


def closed_by(tok, repo, number) -> str:
    """The login that closed an issue or merged a pull request - the list endpoint leaves it out, the item carries it."""
    r = requests.get(f'{GH}/repos/{repo}/issues/{number}', headers=_h(tok), timeout=20)
    r.raise_for_status()
    return str((r.json().get('closed_by') or {}).get('login') or '')


def pr_diff(tok, repo, number) -> str:
    """The pull request's own unified diff, as GitHub serves it - what a review of a PR task is
    a review OF. The checkout's diff is the agent's footprint; this is the contributor's."""
    r = requests.get(f'{GH}/repos/{repo}/pulls/{number}', headers={**_h(tok), 'Accept': 'application/vnd.github.diff'}, timeout=30)
    r.raise_for_status()
    return r.text


def checks(tok, repo, sha):
    """Every check run for a commit, plus the legacy commit statuses some CIs still use.
    {state: success|failure|pending|none, failed: [...], counts} - one verdict, and the
    NAMES of what failed, because 'CI is red' is not something an agent can act on."""
    runs, statuses, unread = [], [], ''
    try:
        r = requests.get(f'{GH}/repos/{repo}/commits/{sha}/check-runs', headers=_h(tok),
                         params={'per_page': 100}, timeout=20)
        r.raise_for_status()
        runs = r.json().get('check_runs') or []
    except requests.RequestException as e: unread = str(e)[:200] or 'not read'
    try:
        r = requests.get(f'{GH}/repos/{repo}/commits/{sha}/status', headers=_h(tok), timeout=20)
        r.raise_for_status()
        statuses = r.json().get('statuses') or []
    except requests.RequestException as e: unread = str(e)[:200] or 'not read'
    done = [c for c in runs if c.get('status') == 'completed']
    bad = [c for c in done if c.get('conclusion') in ('failure', 'timed_out', 'cancelled', 'action_required')]
    bad += [s for s in statuses if s.get('state') in ('failure', 'error')]
    pending = [c for c in runs if c.get('status') != 'completed'] + [s for s in statuses if s.get('state') == 'pending']
    state = 'failure' if bad else 'pending' if pending else 'success' if (runs or statuses) else 'none'
    return {'state': state, 'total': len(runs) + len(statuses), 'pending': len(pending), 'unread': unread,     # ...why part of them could not be read: a verdict over the rest is no verdict
            'at': max([c.get('completed_at') or '' for c in done] + [s.get('updated_at') or '' for s in statuses], default=''),
            'failed': [{'name': c.get('name') or c.get('context'),
                        'url': c.get('html_url') or c.get('target_url'),
                        'summary': ((c.get('output') or {}).get('summary') or c.get('description') or '')[:300]}
                       for c in bad][:8]}


def _pages(tok, path, params=None, cap: int = 20) -> list:
    """Every row of one GitHub list, following its Link header page by page (100 a page, at most `cap` pages). GitHub serves a pull request's
    comments oldest first, so the first page alone held the oldest - the newest, the one that asks for a change, was never read."""
    out, url, q = [], f'{GH}{path}', {'per_page': 100, **(params or {})}
    for _ in range(cap):
        r = requests.get(url, headers=_h(tok), timeout=20, params=q)
        r.raise_for_status()
        out += r.json() or []
        url, q = ((getattr(r, 'links', None) or {}).get('next') or {}).get('url'), None
        if not url: break
    return out


# A REVIEW IS ONE MESSAGE: its verdict, its words and every line note left with it, however many (the owner, 2026-12-25: "is it its own message or
# combined as one?"). An empty COMMENTED one with no notes says nothing.
# A BOT IS HEARD WHERE IT REVIEWED THE CODE - Greptile, CodeRabbit, Copilot, any (the owner, the same day: "it should not filter it out but include
# it"): told from a deploy or coverage notice by the review GitHub holds, never by a name. What it also wrote in the conversation (its summary,
# rewritten in place at each review) goes with its review. APP: GitHub lets only an app the repository installed with write access review as a bot.
VERDICT = {'CHANGES_REQUESTED': 'requested changes on', 'APPROVED': 'approved', 'COMMENTED': 'reviewed'}
TEAM = ('OWNER', 'MEMBER', 'COLLABORATOR', 'APP')     # author_association for people with write access, and our own word for such an app
SAID = 18000                                          # characters of one comment or review handed on


def pr_review_comments(tok, repo, number, since=None):
    """What was said on a pull request, oldest first: each comment in its conversation, and each review whole (`verb`: 'approved', 'requested
    changes on'...). `id` de-duplicates across polls (a review's is 'review-<n>': its own numbering), `notes` the ids of a review's line notes."""
    got = {}
    for kind, path in (('notes', f'/repos/{repo}/pulls/{number}/comments'), ('conversation', f'/repos/{repo}/issues/{number}/comments'),
                       ('reviews', f'/repos/{repo}/pulls/{number}/reviews')):
        try: got[kind] = _pages(tok, path, {'since': since} if since and kind == 'conversation' else None)
        except requests.RequestException: got[kind] = []
    bot = lambda c: (c.get('user') or {}).get('type') == 'Bot'
    who = lambda c: re.sub(r'\[bot\]$', '', (c.get('user') or {}).get('login') or 'github')
    said = lambda c: str(c.get('body') or '').strip()
    row = lambda c, **kw: {'who': who(c), 'assoc': 'APP' if bot(c) else c.get('author_association') or '', 'url': c.get('html_url'), 'path': None, **kw}
    notes, talk, out = {}, {}, []
    for c in got['notes']: notes.setdefault(c.get('pull_request_review_id') or f"note-{c.get('id')}", []).append(c)
    for c in got['conversation']:
        if bot(c): talk.setdefault(who(c), []).append(said(c))
        else: out.append(row(c, id=c.get('id'), kind='conversation', verb='commented', body=said(c)[:SAID], at=c.get('created_at')))
    for r in got['reviews']:
        st, ns = str(r.get('state') or '').upper(), notes.pop(r.get('id'), [])
        if st not in VERDICT or (st == 'COMMENTED' and not said(r) and not ns): continue
        out.append(row(r, id=f"review-{r['id']}" if r.get('id') else None, kind='review', verb=VERDICT[st], at=r.get('submitted_at'), notes=[n.get('id') for n in ns],
                       path=ns[0].get('path') if len(ns) == 1 else None,
                       body='\n\n'.join(filter(None, [said(r), *map(_note, ns), *(talk.get(who(r), []) if bot(r) else [])]))[:SAID]))
    # a line note whose review could not be read stands alone
    out += [row(n, id=n.get('id'), kind='review', verb='commented', path=n.get('path'), body=said(n)[:SAID], at=n.get('created_at')) for ns in notes.values() for n in ns]
    return sorted(out, key=lambda c: str(c.get('at') or ''))


def _note(n) -> str: return f"{n.get('path')}{f':{l}' if (l := n.get('line') or n.get('original_line')) else ''} - {str(n.get('body') or '').strip()}"


def list_accessible_repos(tok):
    r = requests.get(f'{GH}/user/repos', headers=_h(tok), params={'per_page': 100, 'sort': 'pushed'}, timeout=20)
    r.raise_for_status()
    return [{'full_name': x['full_name'], 'description': x.get('description'), 'archived': x.get('archived'),
             'private': bool(x.get('private'))}
            for x in r.json()]


def list_items(tok, repo, since=None, state='open', limit=25):
    """Open issues AND pull requests, newest activity first - the /issues endpoint carries
    both, a 'pull_request' key telling them apart. `since` is an ISO timestamp - GitHub
    returns everything updated after it, and EVERY one of those is read: a poll stamps its window
    done, so a cap there (forty issues closed in one go, the newest 25 read) lost the rest for good.
    `limit` caps only a read with no window."""
    p = {'state': state, 'sort': 'updated', 'direction': 'desc'}
    if since: return _pages(tok, f'/repos/{repo}/issues', {**p, 'since': since})
    r = requests.get(f'{GH}/repos/{repo}/issues', headers=_h(tok), params={**p, 'per_page': min(limit, 100)}, timeout=30)
    r.raise_for_status()
    return r.json()[:limit]




def issue_comments(tok, repo, number, since=None):
    """The conversation ON an issue or PR, oldest first, every page of it. An issue body is what somebody meant to say the day
    they filed it; the answer to "what changed" is usually down here - at its END, which one page of the oldest never reached."""
    return _pages(tok, f'/repos/{repo}/issues/{number}/comments', {'sort': 'created', 'direction': 'asc', **({'since': since} if since else {})})


def whoami(tok) -> str:
    """The login this token acts as - so the hub can tell its OWN comments from a person's."""
    r = requests.get(f'{GH}/user', headers=_h(tok), timeout=20)
    r.raise_for_status()
    return r.json().get('login') or ''


def repo_tree(tok, repo, limit=3000) -> list:
    """Every file path on the default branch, in one call. What a repo COVERS is written in its own
    file names - app/routers/ap_invoice.py, sql/, reports/ - and a README is only what somebody meant
    to build on the day they started. [] for an empty or unreachable repo; never raises."""
    try:
        r = requests.get(f'{GH}/repos/{repo}', headers=_h(tok), timeout=20)
        if r.status_code != 200: return []
        branch = r.json().get('default_branch') or 'main'
        t = requests.get(f'{GH}/repos/{repo}/git/trees/{branch}', headers=_h(tok),
                         params={'recursive': '1'}, timeout=30)
        if t.status_code != 200: return []
        return [x['path'] for x in (t.json().get('tree') or []) if x.get('type') == 'blob'][:limit]
    except Exception:
        return []


def ci_verified_paths(tok, repo) -> list:
    """The paths this repository's OWN CI rebuilds and refuses to see differ (`git diff --exit-code -- <paths>` in a workflow
    on the default branch): a committed build output CI proves is exactly what the source builds to. [] on any doubt."""
    import base64
    try:
        r = requests.get(f'{GH}/repos/{repo}/contents/.github/workflows', headers=_h(tok), timeout=20)
        if r.status_code != 200: return []
        out = []
        for f in r.json() or []:
            if not str(f.get('name') or '').endswith(('.yml', '.yaml')): continue
            y = requests.get(f['url'], headers=_h(tok), timeout=20)
            if y.status_code != 200: continue
            text = base64.b64decode(y.json().get('content') or '').decode('utf-8', 'replace')
            for m in re.finditer(r'git diff --exit-code\s+--\s+([^\n;&|#]+)', text): out += m.group(1).split()
        return sorted({p.strip('/') for p in out if p and not p.startswith('-')})
    except Exception:
        return []


def readme_text(tok, repo) -> str:
    """The repo's README (decoded), '' when there isn't one."""
    import base64
    r = requests.get(f'{GH}/repos/{repo}/readme', headers=_h(tok), timeout=20)
    if r.status_code == 404: return ''
    r.raise_for_status()
    return base64.b64decode(r.json().get('content') or '').decode('utf-8', 'replace')
