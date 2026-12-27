"""Repository selection is independent of visibility, polling and token grants."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Route:
    candidates: tuple
    preferred: int
    selected: int
    reason: str

    @property
    def explicit(self):
        return bool(self.preferred or len(self.candidates) > 1)


def _key(repo):
    return 'github.route.' + repo.lower()


def multiple(store):
    return hasattr(store, 'connectors_by_type') and sum(
        bool(c.get('Active') and c.get('HasSecret')) for c in store.connectors_by_type('github')) > 1


def write_target(store, repo, home=''):
    """The connection a write to `repo` goes by. `home`: the repository of the checkout it is made from - a contributor's fork no connection lists goes by
    the one the owner chose for the repository its pull request is on (2026-12-26: his approved push to a fork was refused with no way past it)."""
    route = resolve(store, repo)
    if not route.selected and not route.reason and home: route = resolve(store, home)
    if route.reason: raise PermissionError(route.reason)
    if not route.selected and multiple(store):
        raise PermissionError('Choose a GitHub connection by listing this repository in Connections before writing.')
    return route.selected


def resolve(store, repo, sources=None, cards=None):
    """Never substitute another credential when the owner's choice is unavailable."""
    name = str(repo or '').strip().lower()
    empty = Route((), 0, 0, '')
    if not name or not store: return empty
    if sources is None: sources = store.list_sources(active_only=False)
    ids = {s['ConnectorId'] for s in sources if s.get('Channel') == 'github' and s.get('ConnectorId')
           and str(s.get('Address') or '').lower() == name}
    pref = str(store.get_setting(_key(name), '') or '') if hasattr(store, 'get_setting') else ''
    preferred = int(pref) if pref.isdecimal() else 0
    if not ids and not preferred: return empty
    if cards is None: cards = {i: store.get_connector(i) for i in ids}
    choices = tuple(sorted(i for i in ids if (cards.get(i) or {}).get('Type') == 'github'))
    if not preferred and len(choices) < 2:
        return Route(choices, 0, next(iter(choices), 0), '')
    usable = {i for i in choices if cards[i].get('Active') and cards[i].get('HasSecret')}
    if preferred in usable:
        return Route(choices, preferred, preferred, '')
    why = 'The chosen connection is unavailable' if preferred else 'Multiple GitHub connections list this repository'
    return Route(choices, preferred, 0, f'{why}. Choose a connection for {name} in Connections → GitHub.')


def choose(store, repo, cid, previous):
    """Called only by the owner's settings endpoint. Does not change inbound subscriptions."""
    if not re.fullmatch(r'[\w-]+/[\w.-]+', repo, re.ASCII):
        raise ValueError('Invalid repository name.')
    with store.lock:
        route = resolve(store, repo)
        if route.preferred != previous:
            raise ValueError('This choice changed. Reload Connections before saving.')
        if cid:
            card = store.get_connector(cid) or {}
            if cid not in route.candidates or not card.get('Active') or not card.get('HasSecret'):
                raise ValueError('Select an active GitHub connection that lists this repository and has a saved token.')
        store.set_setting(_key(repo), str(cid or ''), 'owner')


def annotate(store, sources):
    """Local settings only. Do not test credentials or probe GitHub while rendering tabs."""
    rows = [s for s in sources if s.get('Channel') == 'github' and s.get('Address')]
    if not rows: return
    cards = {c['ConnectorId']: c for c in store.connectors_by_type('github')}
    groups = {}
    for s in rows: groups.setdefault(s['Address'].lower(), []).append(s)
    for repo, group in groups.items():
        route = resolve(store, repo, group, cards)
        for s in group:
            s['GitHubRoute'] = {'preferred': route.preferred, 'selected': route.selected, 'reason': route.reason}
