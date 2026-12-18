"""What Close out does on GitHub - the owner's CHOICES, on the GitHub connection card (the owner, 2026-09-28: "let's make
this on the connector setup ... what close/merge pr does and what permissions they need").

Choices only. What each repository REQUIRES - branch protection, required checks and reviews, rulesets - is never copied
here: GitHub states it per pull request as `mergeable_state`, read fresh at every close-out, and GitHub's own refusal is
the last word. A copy would go stale and disagree with the rule it copied.

The connection holds the defaults (ConfigJson `closeout`); a followed repository may override any of them (its source's
ConfigJson `closeout`), because two repos can close out differently.
"""
import json

DEFAULTS = {
    'pr': 'merge',          # merge | task - Close out merges the pull request, or only closes the task and leaves it
    'method': 'squash',     # squash | merge | rebase - used when the repo allows it, else the first it does
    'red': 'merge',         # merge | ask - checks the repo does NOT require are red: merge with a note, or stop and ask
    'anyway': False,        # Close out anyway past the repo's own rules - an admin token only, and only on this press
    'update': True,         # offer Update branch when the pull request is behind and its author allows maintainer edits
    'rerun': True,          # offer Re-run checks when checks failed
    'issue': True,          # Close out on a task from an issue closes the issue
    'comment': True,        # the reply to the PR/issue author is posted as the close-out's comment
}
CHOICES = {'pr': ('merge', 'task'), 'method': ('squash', 'merge', 'rebase'), 'red': ('merge', 'ask')}


def _json(s) -> dict:
    try: return json.loads(s or '{}') or {}
    except (TypeError, ValueError): return {}


def clean(d: dict) -> dict:
    """Only known keys with allowed values - what the card may save."""
    out = {}
    for k, v in (d or {}).items():
        if k not in DEFAULTS or v is None: continue
        if k in CHOICES:
            if v in CHOICES[k]: out[k] = v
        else: out[k] = bool(v)
    return out


def cfg(store, repo: str = None) -> dict:
    """The close-out settings in force for `repo`: defaults, then the connection's, then the repo's own override."""
    conn = store.github_for(repo) or {}
    out = {**DEFAULTS, **clean(_json(conn.get('ConfigJson')).get('closeout'))}
    if repo:
        rows = [s for s in store.list_sources(active_only=False)
                if s.get('Channel') == 'github' and str(s.get('Address') or '').lower() == repo.lower()]
        src = next((s for s in rows if s.get('ConnectorId') == conn.get('ConnectorId')), None)
        if not src and len(rows) == 1 and not rows[0].get('ConnectorId'): src = rows[0]
        if src: out.update(clean(_json(src.get('ConfigJson')).get('closeout')))
    return out


READS = (1.5, 3, 5)      # seconds between the reads of a pull request whose state GitHub is still working out (assess)


class Refused(RuntimeError):
    """A close-out GitHub's state says cannot run now - with what the card may offer instead."""
    def __init__(self, reason: str, offers=()):
        super().__init__(reason); self.offers = list(offers)


def assess(store, repo: str, number: int, pr: dict = None, reads: tuple = READS[:1]) -> dict:
    """ONE READING OF THE PULL REQUEST, for drawing the card and for guarding the merge alike (the owner, 2026-09-28: "the
    close out should use api to get the state of the pr and have the correct buttons"):
    {state, ok, reason, note, offers, method, pr} - `ok` is whether Close out may merge now; `offers` are the card's
    other buttons (update, rerun, anyway); `note` rides with an allowed merge (red checks the repo does not require). `reads`: the waits
    before each read again of a state GitHub is still working out - one short one to draw a card, all of READS at the press that merges."""
    import time
    from . import github
    from .ci import _conn
    tok, c = _conn(store, repo)['Secret'], cfg(store, repo)
    p, ran = pr or github.pr(tok, repo, number), None
    # ...A STATE GITHUB IS STILL WORKING OUT IS READ AGAIN, NEVER TAKEN AS ITS VERDICT (the owner's report, 2026-12-18: a mergeable pull request
    # with its checks passed was refused on a `blocked` read while GitHub had not yet caught up): `unknown` while it computes, `blocked` or
    # `unstable` while a check still runs - read again, then it stands as GitHub last said it
    for wait in (*reads, None):
        st, ran = p.get('mergeable_state') or 'unknown', None
        if p.get('merged') or p.get('state') != 'open' or st not in ('unknown', 'blocked', 'unstable'): break
        if st != 'unknown':
            try: ran = github.checks(tok, repo, p['sha'])
            except Exception: break
            if ran.get('failed') or not ran.get('pending'): break
        if wait is None: break
        time.sleep(wait); p = github.pr(tok, repo, number)
    info = github.repo_info(tok, repo)
    admin = bool(info['permissions'].get('admin'))
    method = c['method'] if c['method'] in info['methods'] else (info['methods'] or ['squash'])[0]
    base, st = p.get('base') or 'the base branch', p.get('mergeable_state') or 'unknown'
    out = {'state': st, 'ok': False, 'reason': '', 'note': '', 'offers': [], 'method': method, 'pr': p}
    if p.get('merged'): return {**out, 'state': 'merged', 'reason': f"#{number} is already merged on GitHub"}
    if p.get('state') == 'closed': return {**out, 'state': 'closed', 'reason': f"#{number} was closed on GitHub without merging"}
    # THE TOKEN'S OWN GRANTS, not the user's role (2026-09-29: the role read admin, the merge got a 403). A missing grant is
    # the owner's to add on GitHub - never a conflict to send back to the agent, and never a button that can only fail.
    # ...what is already known, never a probe: this reading runs to draw a card and sends nothing (the settings page's check probes)
    g = github.grants(tok, repo, probe=False)
    need = [f"{github.PERMS[k]}: write" for k in ('contents', *(('pull_requests',) if p.get('draft') else ())) if g.get(k) is False]
    if need:
        return {**out, 'state': 'denied', 'kind': 'permission', 'needs': ', '.join(need),
                'reason': f"the GitHub token may not merge here - it needs {' and '.join(need)} for {repo} ({github.WHERE})"}
    unsaid = (f"your reply cannot be posted as the comment - the token needs Issues: write for {repo}"
              if c['comment'] and g.get('issues') is False else '')
    out['note'] = unsaid
    red, running = [], 0
    if st in ('unstable', 'blocked'):
        try: ran = ran or github.checks(tok, repo, p['sha']); red, running = [f['name'] or '?' for f in ran['failed']], int(ran.get('pending') or 0)
        except Exception: red = []
    rerun = ['rerun'] if c['rerun'] and red and g.get('actions') is not False else []
    if st == 'dirty':
        return {**out, 'reason': f"it has merge conflicts with {base} - send it back to the agent to resolve them, or ask its author"}
    if st == 'behind':
        can = (p.get('same_repo') or p.get('maintainer_can_modify')) and g.get('pull_requests') is not False
        return {**out, 'reason': f"it is behind {base}, and this repository requires it to be up to date"
                + ('' if can or not c['update'] else " - its author has not allowed maintainers to update it"),
                'offers': ['update'] if c['update'] and can else []}
    if st == 'blocked' and red:
        return {**out, 'reason': f"its required checks are failing ({', '.join(red)})", 'offers': rerun + (['anyway'] if c['anyway'] and admin else [])}
    if st == 'blocked' and running:
        return {**out, 'reason': f"GitHub still reads it as blocked while {running} check{'s' if running > 1 else ''} run{'' if running > 1 else 's'} - "
                                 "press again once they finish"}
    if st == 'unstable' and red:
        if c['red'] == 'ask':
            return {**out, 'reason': f"checks this repository does not require are failing ({', '.join(red)})", 'offers': rerun + ['anyway']}
        return {**out, 'ok': True, 'note': '; '.join(x for x in (f"checks this repository does not require are failing ({', '.join(red)})", unsaid) if x),
                'offers': rerun}
    # clean, has_hooks, draft (marked ready first), unknown, and blocked with no check failing or running - a required review, or a rule an
    # admin passes: GitHub decides at the merge, and its own refusal is what the card says
    return {**out, 'ok': True}


# what each choice needs from the token, in GitHub's words for a fine-grained token, and the role that carries it
NEEDS = (
    ('pr', 'Merge a pull request', 'Contents: write', 'push'),
    ('update', 'Update a behind branch', 'Pull requests: write', 'push'),
    ('rerun', 'Re-run failed checks', 'Actions: write', 'push'),
    ('issue', 'Close an issue', 'Issues: write', 'triage'),
    ('comment', 'Post your reply as the comment', 'Issues / Pull requests: write', 'triage'),
    ('anyway', 'Finish anyway, past the repo\'s rules', 'Contents: write, and the admin role', 'admin'),
    ('close', 'Close a pull request without merging', 'Pull requests: write', 'push'),
)
GRANT_OF = {'pr': 'contents', 'update': 'pull_requests', 'rerun': 'actions', 'issue': 'issues', 'comment': 'issues', 'anyway': 'contents',
            'close': 'pull_requests'}
_ROLE = ('pull', 'triage', 'push', 'maintain', 'admin')


def check(store) -> list:
    """Per followed repository: every close-out act the settings turn on, and whether the token may do it there - the
    user's role AND the token's own grant (github.grants), read fresh: a fine-grained token with no grants still
    reports its user's admin role."""
    from . import github
    from .ci import _conn
    rows, seen = [], set()
    for s in store.list_sources(active_only=True):
        if s.get('Channel') != 'github': continue
        if s['Address'].lower() in seen: continue
        seen.add(s['Address'].lower())
        repo, c = s['Address'], cfg(store, s['Address'])
        # ...each repository with the token of the card that reaches it (store.github_for): two accounts are two tokens
        try: tok = _conn(store, repo)['Secret']; info = github.repo_info(tok, repo)
        except Exception as e:
            rows.append({'repo': repo, 'error': str(e)[:200]}); continue
        perms, g = info['permissions'], github.grants(tok, repo, fresh=True)
        have = max((i for i, r in enumerate(_ROLE) if perms.get(r)), default=-1)
        acts = []
        for key, what, needs, role in NEEDS:
            on = (c[key] == 'merge') if key == 'pr' else True if key == 'close' else bool(c[key])
            if not on: continue
            # the role says the USER may; the grant says THIS TOKEN may - both, or GitHub refuses at the act
            acts.append({'key': key, 'what': what, 'needs': needs, 'ok': have >= _ROLE.index(role) and g.get(GRANT_OF[key]) is not False,
                         'role_ok': have >= _ROLE.index(role), 'grant_ok': g.get(GRANT_OF[key]) is not False})
        rows.append({'repo': repo, 'role': _ROLE[have] if have >= 0 else 'none', 'methods': info['methods'],
                     'method': c['method'] if c['method'] in info['methods'] else (info['methods'] or ['squash'])[0], 'acts': acts})
    return rows
