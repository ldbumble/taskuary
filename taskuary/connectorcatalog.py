"""THE connector catalogue, once (taskuary/connectorcatalog.json): every card the Connections tab shows,
working or planned. The tab reads the same file (connectorCatalog.js); the Advisor is handed the cards nothing
here reads and decides itself which one the owner's threads are about (assistant.connect_evidence). A word
matcher over each card's `match` names decided that until 2026-10-11 and is gone: "Federal Holiday - Monday
October 12th" was a thread about Monday.com. The catalogue used to live only in the page's JavaScript, where
the server could not read a word of it (2026-09-18)."""
import json, re
from functools import lru_cache
from pathlib import Path

_PATH = Path(__file__).with_name('connectorcatalog.json')


@lru_cache(maxsize=1)
def _raw() -> dict: return json.loads(_PATH.read_text(encoding='utf-8'))
def cards() -> list: return _raw()['cards']


def source_types() -> tuple:
    """Where work comes in: the working cards of the groups the catalogue marks as sources (its `sources`), in its own order.
    Setup's main source is any one of them - mail, chat or a task system (the owner, 2026-10-21: "normally it's email ... any
    messaging/email/task system (e.g. monday.com) as an option") - so the list is the catalogue's, never a name list here."""
    gs = _raw()['sources']['groups']
    # ...a vendor's MCP server (remotemcp.py) or a keyed API read (apireads.py) brings nothing in: a tool the agents reach out with;
    # a mailbox preset (Fastmail, Proton Mail) is an IMAP card with its servers filled in, never a connector type of its own
    from .apireads import types as reads
    from .assistant_bots import KINDS as private_bots
    return tuple(c['type'] for c in cards() if c.get('group') in gs and not c.get('planned') and not c.get('preset') and not c.get('mcp')
                 and c['type'] not in private_bots and c['type'] not in reads())


def lists(t: str) -> dict:
    """HOW A CONNECTOR LISTS ITS OWN OBJECTS (the owner, 2026-12-04: "it should work on all tools of course"): {word, tool, with, rows, name,
    where} - one read of its own (`tool` with `with`), the rows under `rows` (a dotted path; the answer itself where none), each object's
    `name` (a dotted key, or keys joined with '.'), only those matching `where` (true: the key is there), each called by its `word` ('project',
    'repo', 'folder'). Its card's own `lists`, else a database's tables by its catalogue query (databases.lists); {} - it lists nothing."""
    from .databases import lists as tables
    return (by_type(t) or {}).get('lists') or tables(t)


def own_groups() -> tuple:
    "The groups whose cards sign into the owner's own systems (the catalogue's `own_systems`): a report source on one is theirs by default."
    return tuple(_raw().get('own_systems', {}).get('groups') or ())


@lru_cache(maxsize=1)
def _types() -> dict: return {c['type']: c for c in reversed(cards())}         # ...an index: every find and listing asks it hundreds of times
def by_type(t: str) -> dict | None: return _types().get(t)
# ONE SYSTEM, MANY DOORS (the owner, 2026-12-19: "one connector you can connect in multiple ways"): a card that names its `system` - a vendor's
# MCP server, an Atlassian door into Jira - is a way into that system, as its CLI is. Every door of a system is ruled by one Authority (store
# keeps it so), and the agent and his Connections page see the system once
def system_of(t: str) -> str: return str((by_type(t) or {}).get('system') or t or '')


# WHAT A CARD'S SIGN-IN IS TO THE CLI A WALLED AGENT RUNS FOR IT (the owner, 2026-12-08: "fix all connected cards get through sandbox"): a card
# whose system an agent drives through its own command-line tool names it as its `cli` - {name, token: the variable its key goes in, config:
# the variable naming its config folder, host: the one naming the card's own host, env / files: the variables and its config folder's files
# filled from the card's own fields (fields) - a database's server, user and name; sql / flags: a database client's statement flags and the
# bare flags its line may carry and still be the card's}. The wall never holds the key: the gate's launcher of that name (gate.gated) asks
# Taskuary, which judges the line as any shell line and runs it with the card's key (shellgate.host_run). Every other card is driven through
# Taskuary's own tools, which run here, with its key, already (the owner, 2026-12-10: "a service he connected is connected on every road")
def clis() -> dict: return {c['cli']['name']: {**c['cli'], 'type': c['type']} for c in cards() if c.get('cli')}
def fields(c: dict) -> dict:
    "A card's connection by name: its settings, the pieces a `conn_str` carries, its engine's default port, and its key as `password`."
    from urllib.parse import unquote, urlsplit
    from .databases import ENGINES
    try: cfg = json.loads(c.get('ConfigJson') or '{}') or {}
    except (TypeError, ValueError): cfg = {}
    u = urlsplit(str(cfg.get('conn_str') or '').strip())
    try: url = {'host': u.hostname, 'port': u.port, 'user': unquote(u.username or ''), 'password': unquote(u.password or ''), 'database': u.path.strip('/')}
    except ValueError: url = {}
    f = {k: v for k, v in {**cfg, **(url if u.netloc else {}), **({'password': c['Secret']} if c.get('Secret') else {})}.items() if v not in (None, '')}
    return {'port': p, **f} if (p := (ENGINES.get(c.get('Type')) or ('', None))[1]) else f


# A CARD'S SECRET CONFIG FIELDS, DECLARED ONCE: each card's `secret_config` here, and a keyed API read's `write_only` (apireads.json).
# They are sealed in the column (store.py through vault.py) and never sent back to the browser (guard.masked_config) - by what the card
# declares, never by a key's name. An app password kept in ConfigJson beside a sealed Secret sat there as text until 2026-11-24.
@lru_cache(maxsize=1)
def secret_config() -> dict:
    from .apireads import write_only
    out = {c['type']: tuple(c['secret_config']) for c in cards() if c.get('secret_config')}
    for t, ks in write_only().items(): out[t] = tuple(dict.fromkeys((*out.get(t, ()), *ks)))
    return out
def secret_keys(t) -> tuple: return secret_config().get(t, ())

# ...AND A SECRET IT DOES NOT DECLARE IS ONE BY ITS SHAPE (red team #3): an MCP card's headers.Authorization, a local server's env.API_KEY,
# a dsn, a webhook address sat in ConfigJson as text and went to an agent's GET /api/connectors. A credential's field name (camelCase,
# dashes and all), everything in a headers or env map, and an address carrying a password are secret wherever they sit.
_NAMES = frozenset({'secret', 'password', 'passwd', 'passphrase', 'token', 'cookie', 'cookies', 'authorization', 'dsn', 'conn_str',
                    'connection_string', 'credential', 'credentials', 'webhook', 'webhook_url', 'apikey', 'bearer'})
_ENDS = ('_secret', '_password', '_passwd', '_passphrase', '_token', '_key', '_cookie', '_dsn', '_credentials', '_conn_str', '_webhook_url')
_MAPS = frozenset({'headers', 'http_headers', 'extra_headers', 'env', 'environment', 'env_vars'})
_USERINFO = re.compile(r'^[a-z][\w+.-]*://[^/@\s:]*:[^/@\s]+@', re.I)

def _snake(k) -> str: return re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', str(k)).lower().replace('-', '_')
def secret_name(k) -> bool: return (n := _snake(k)) in _NAMES or n.endswith(_ENDS)

def map_secrets(x, f, declared=(), within=False, top=True):
    """`x` (a card's config) with each secret string in it passed through `f`; a None from `f` drops it. Secret: a key the card declares
    (top level), a key named as a credential, all of a headers/env map or a credential's own object, and an address with a password in it."""
    if isinstance(x, list): return [w for o in x if (w := map_secrets(o, f, declared, within, False)) is not None or o is None]
    if isinstance(x, str): return f(x) if x and (within or _USERINFO.match(x)) else x
    if not isinstance(x, dict): return x
    out = {}
    for k, v in x.items():
        s = within or (top and k in declared) or secret_name(k)
        w = map_secrets(v, f, declared, s or (isinstance(v, dict) and _snake(k) in _MAPS), False)
        if w is not None or v is None: out[k] = w
    return out


# A CARD NOT SIGNED IN SAYS SO IN PLAIN WORDS, WITH THE WAY TO IT (design round 6, D8: a post failed "save the app's Client ID and Client Secret
# ... or paste a token from the developer portal's OAuth token generator" - setup words, and nothing to press). One line for every connector
def not_signed_in(t: str) -> str:
    n = (by_type(t) or {}).get('title') or t
    return f"{n} isn't signed in - [open its card](#connector={t}) in Connections and press Sign in with {n}"


# IS THIS CONNECTION CONNECTED - ONE ANSWER (rule 3). The Connections page asked it six ways, the phone a seventh and triage an eighth:
# a card switched on and never signed in read "Not set up" on the page while triage and the agents were told they could reach it, and a
# failing card read "connection ✓" in the data-source picker. `state` decides; the API sends it (State) and every surface reads that.
# A card with no sign-in of its own is on once it is switched on: the catalogue's `keyless` cards (a local folder, a free public feed),
def service(t: str) -> str: return t.removesuffix('_mcp').removesuffix('_api')     # one service, its API card and its own MCP server's: `linear`, `linear_mcp`
# a keyless or borrowed-sign-in API read (apireads, the page's `bare`), excluding MCP servers whose terminal login is separate.
def keyless(t: str) -> bool:
    from . import apireads
    s, c = apireads.table().get(t), by_type(t) or {}
    borrowed = s and s.get('auth') in apireads.SIGN_INS and s.get('auth') != 'oauth' and not s.get('key')     # another card's sign-in
    return bool(c.get('keyless') or (s and (s.get('keyless') or borrowed)))
def signed_in(c: dict, srcs=()) -> bool:
    "A card that is on and holds what it needs to reach its system - a card switched on and never signed in is not (the walks, 2026-11-18)."
    if not c.get('Active'): return False
    if (by_type(c.get('Type')) or {}).get('mcp'):
        return bool(c.get('HasSecret') or c.get('Secret'))
    try: cfg = json.loads(c.get('ConfigJson') or '{}') or {}
    except (TypeError, ValueError): cfg = {}
    return bool(c.get('HasSecret') or c.get('LastSyncAt') or c.get('Secret') or (isinstance(cfg, dict) and cfg.get('google_refresh_token'))
                or keyless(c.get('Type')) or any(s.get('Active') and s.get('ConnectorId') == c.get('ConnectorId') for s in srcs or ()))


def set_up(c: dict, srcs=()) -> bool: return signed_in({**(c or {}), 'Active': 1}, srcs)     # ...holds what it needs, switched on or off


def lapsed(err) -> bool:
    """The system refused the sign-in the card holds: the lapse lines this app writes (msauth, googlecal and chatgptauth's "sign-in has
    lapsed", imapmail.GOOGLE_REFUSED, teamsweb.SIGNED_OUT) and OAuth's own refusal code. Gmail's raw "invalid_grant" missed the page's
    word list, and the card said "Not answering - click to fix it" over a sign-in to do (2026-11-19)."""
    from .imapmail import GOOGLE_REFUSED
    from .teamsweb import SIGNED_OUT
    s = str(err or '')
    return any(m in s for m in ('sign-in has lapsed', 'invalid_grant', GOOGLE_REFUSED, SIGNED_OUT))
def signed_out(c: dict) -> bool:
    """...a token past the day its service gave it (LinkedIn's 60 days: known before any press fails on it), and a key or token the
    system answered 401 to (say.turned_away): a revoked GitHub token read "last test failed" on
    its card (2026-11-25). Not on a card whose own sign-in renews itself - its renewal says "lapsed" when it fails, and a 401 over a
    renewed sign-in is the service's trouble (a Microsoft outage, 2026-11-12)."""
    if not (c or {}).get('Active'): return False
    from .say import turned_away
    err = c.get('LastError')
    try: cfg = json.loads(c.get('ConfigJson') or '{}') or {}
    except (TypeError, ValueError): cfg = {}
    renews = isinstance(cfg, dict) and (cfg.get('auth') == 'user' or bool(cfg.get('google_refresh_token')))
    return lapsed(err) or bool(not renews and (err and turned_away(RuntimeError(err)) or isinstance(cfg, dict) and _past(cfg.get('expires_at'))))
def _past(at) -> bool:
    from datetime import datetime, timezone
    try: return datetime.fromisoformat(str(at)) < datetime.now(timezone.utc)
    except (TypeError, ValueError): return False


LINES = {'connected': 'Connected', 'not_signed_in': 'Not signed in', 'signed_out': 'Needs sign-in',
         'failing': 'Not answering - open it to fix it', 'off': 'Not set up', 'needs_model': 'Needs its model - pick one it lists'}
def needs_model(c: dict) -> bool:
    "An AI card whose provider runs only the model he names (llm.needs_model) and whose box names none."
    from .llm import needs_model as named_only
    if not named_only((c or {}).get('Type') or ''): return False
    try: cfg = json.loads(c.get('ConfigJson') or '{}')
    except (TypeError, ValueError): cfg = {}
    return not str((cfg if isinstance(cfg, dict) else {}).get('model') or '').strip()
def state(c: dict, srcs=()) -> dict:
    """{state, line, fix}: 'connected' | 'not_signed_in' | 'signed_out' | 'needs_model' | 'failing' | 'off', its plain line, and the
    card's link. `srcs` are the store's sources: a card a source of its own reads through is signed in by it. An AI card on with no model
    (saved before setup asked for one) is lit as needing it, never read as connected while every call on it fails."""
    k = ('off' if not c.get('Active') else 'signed_out' if signed_out(c) else 'not_signed_in' if not signed_in(c, srcs)
         else 'needs_model' if needs_model(c) else 'failing' if c.get('LastError') else 'connected')
    return {'state': k, 'line': LINES[k], 'fix': '' if k == 'connected' else f"#connector={c.get('Type') or ''}"}
# WHICH OF A CARD'S SETTINGS ARE SET, BY NAME (design flaw #4: an agent asked whether a connection works had its state and last error, and
# read the app's source for what the card still lacked). What it holds is its row's; what it needs is what its entry declares - a keyed
# API read's `fields` (apireads.json) - and what its state says it lacks. A name, never a value.
def settings(c: dict, st: str = '') -> tuple:
    "(set, not set) of card `c` in state `st`: the names of what it holds, and of what it declares or its state says it lacks."
    from . import apireads
    try: cfg = json.loads(c.get('ConfigJson') or '{}') or {}
    except (TypeError, ValueError): cfg = {}
    held = sorted(k for k, v in (cfg if isinstance(cfg, dict) else {}).items() if v not in (None, '', [], {}))
    key = bool(c.get('HasSecret') or c.get('Secret'))
    need = [k for _, k in (apireads.table().get(c.get('Type')) or {}).get('fields') or ()]
    lacks = [*(['its key or sign-in'] if st in ('not_signed_in', 'signed_out') else []), *(['model'] if st == 'needs_model' else []),
             *(k for k in need if k not in held)]
    return [*(['its key'] if key else []), *held], list(dict.fromkeys(lacks))
def is_connected(c: dict, srcs=()) -> bool: return state(c, srcs)['state'] == 'connected'
SIGNED_IN = ('connected', 'failing', 'signed_out', 'needs_model')     # signed in once: a card failing for a moment is still his system, said as failing
def connected(store, failing=False) -> list:
    """The cards that are connected, each with its State: what Connections counts and the phone says. failing=True keeps a card that is
    signed in but failing or lapsed right now - triage and the agents are still told of it, with its line, never as if it were gone."""
    srcs = store.list_sources() if hasattr(store, 'list_sources') else ()
    ok = SIGNED_IN if failing else ('connected',)
    return [c | {'State': st} for c in store.list_connectors() or [] if (st := state(c, srcs))['state'] in ok]
def as_now(c) -> str:
    "' - not answering right now' / ' - needs sign-in right now' for a card connected(failing=True) kept, '' for a connected one."
    st = c.get('State') or {}
    return '' if st.get('state') in (None, 'connected') else f" - {st['line'].split(' - ')[0].lower()} right now"


def connected_count(store, cli_connections: dict) -> int:
    """How many connections Connections says are connected: the cards, and every connected AI CLI agent beside them. The page counted
    the cards alone and said "0 connected" over its own AI CLI agents card reading Connected (2026-10-19 UI walk)."""
    return len(connected(store)) + len(cli_connections or {})


# WHAT THE OWNER PRESSES, PER CONNECTOR (the catalogue's `actions`, the owner 2026-11-05): the fields an act's card shows, which the owner
# may change before the press, which the agent may name, and the per-connection defaults. One card draws them all (ActionCard.jsx).
def site_card(host) -> dict | None:
    "The card whose own site `host` is on (its `hosts`, by the host's end: www.linkedin.com is linkedin.com's) - None for a site no card names."
    h = str(host or '').lower().rstrip('.')
    return next((c for c in cards() for d in c.get('hosts') or [] if h == d or h.endswith('.' + d)), None)
def actions(t: str) -> list: return list((by_type(t) or {}).get('actions') or [])
def action_for(tool: str, p: dict = None) -> dict | None:
    """The declared act a run_tool on `tool` is, with the card it belongs to - None for a tool no card sets up for a press. A poll (`p`) carries
    its question and choices too: an ordinary post has no such boxes, on its card or in what it takes."""
    act = next(({**a, 'card': c['type']} for c in cards() for a in c.get('actions') or [] if a.get('tool') == tool), None) if tool else None
    if act and act.get('poll') and 'poll_question' in (p or {}): act['fields'] = [act['fields'][0], *act['poll'], *act['fields'][1:]]
    return act
def field(act: dict, key: str) -> dict | None: return next((f for f in (act or {}).get('fields') or [] if f['key'] == key), None)
# A FIELD IS GIVEN BY THE NAME THAT SAYS WHAT IT TAKES (walk 25, 2026-11-26: a LinkedIn post carries a picture or a video, and the field its
# agent was told to put the video in was `image`): `as` is that name - what an agent is told and gives - and `key` what the card keeps. The
# key itself is taken as before
def given(f: dict) -> str: return f.get('as') or f['key']
# WHAT A POST CARRIES THROUGH ITS CONNECTION, AS A FACT (a replay, 2026-12-11: LinkedIn was connected, its agent had a video for it, was never
# told the connection carries one, and went round it through the site to a sign-in). Read off the act's own fields - its words' `max` (the
# limit too_long refuses by) and its picture field, `video` where that network's upload takes a video too - so no list beside it drifts
def takes_video(act: dict) -> bool: return any(f['type'] == 'image' and f.get('video') for f in (act or {}).get('fields') or ())
def carries(act: dict) -> str:
    "'carries text up to 3000 characters and one picture or video' - what a post act's connection carries; '' for an act that is no post."
    if (act or {}).get('kind') != 'post': return ''
    n = next((f['max'] for f in act.get('fields') or () if f['type'] == 'text' and f.get('max')), None)
    pic = next((f for f in act.get('fields') or () if f['type'] == 'image'), None)
    media = f"one picture or video in `{given(pic)}`" if takes_video(act) else f"one picture in `{given(pic)}`, no video" if pic else 'no picture or video'
    poll = ' Or a native poll: `propose` with `poll` {question, options, duration} - 2-4 options, no media, SEVEN_DAYS unless given.' if act.get('poll') else ''
    return f"Carries {f'text up to {n} characters' if n else 'text'} and {media}." + poll
def keyed(act: dict, p: dict) -> dict:
    "`p` with each field given by its `as` name kept under its key - one given by the key stands."
    names = {f['as']: f['key'] for f in (act or {}).get('fields') or [] if f.get('as')}
    return {**{k: v for k, v in p.items() if k not in names}, **{names[k]: v for k, v in p.items() if k in names and names[k] not in p}}
def text_key(act: dict) -> str | None:
    "The act's words the owner edits in its box (a post's `text`, a tracker comment's `body`)."
    return next((f['key'] for f in (act or {}).get('fields') or [] if f['type'] == 'text' and f.get('edit')), None)
# A POST'S LENGTH AS ITS NETWORK COUNTS IT (the owner's live task, 2026-11-25): X counts a link as 23 characters whatever its length, so a post
# of 249 read "314 of 280" on its card and its press would have refused it. A field's `max` is its network's limit; `link_counts`, where it
# declares one, what each link counts for. The card's counter (actionCard.lengthOf) reads the same two
LINK = re.compile(r'https?://\S+')
def length(f: dict, text) -> int:
    "How long `text` is against field `f`'s `max`: its characters, each link as `link_counts` where the field declares it."
    t = str(text or '')
    return len(LINK.sub(lambda m: 'x' * int(f['link_counts']), t) if (f or {}).get('link_counts') else t)
def too_long(act: dict, p: dict) -> str:
    "'' when every limited field of `p` is within its network's limit, else what to shorten, with the limit and its count."
    for f in (act or {}).get('fields') or []:
        if f.get('max') and (n := length(f, (p or {}).get(f['key']))) > int(f['max']):
            who = (by_type(act.get('card')) or {}).get('title') or act.get('card') or 'This network'
            link = f", a link counting {f['link_counts']}" if f.get('link_counts') else ''
            return f"{who} allows {f['max']} characters in a {str(f.get('label') or f['key']).lower()}{link}; this one is {n} - shorten it"
    return ''
# A FIELD AS ITS CARD SAYS IT (the card gallery, 2026-11-25: a QuickBooks bill read "Write quickbooks bill on QuickBooks Online", "amount: 200" and
# "vendor: Payworth (id 58)" in one box): money in its unit ("$200.00"), a thing the system runs on an id by its name with the id beside it,
# else as given - and the act's title in plain words from its declared `head`. The page reads the same two (actionCard.shownOf / headOf)
def shown(f: dict, p: dict, ids: bool = True) -> str:
    v = (p or {}).get(f['key'])
    if v is None or v == '': return ''
    if f.get('type') == 'money':
        u = str(f.get('unit') or '')
        try: return f"{u}{float(str(v).replace(',', '').replace(u, '') if u else str(v).replace(',', '')):,.2f}"
        except ValueError: return str(v)
    i = (p or {}).get(f.get('id') or '')
    return f'{v} (id {i})' if ids and i not in (None, '') else str(v)
def head(act: dict, p: dict) -> str:
    "An act's card title in plain words ('Bill for Payworth - $200.00 on QuickBooks'), from its `head`; '' where it declares none."
    fs = {f['key']: f for f in (act or {}).get('fields') or []}
    return re.sub(r'\{(\w+)\}', lambda m: shown(fs.get(m[1]) or {'key': m[1]}, p, False), str((act or {}).get('head') or ''))
def missing(act: dict, p: dict) -> list:
    "The fields act `act` cannot be a card without that `p` leaves empty: each its title names (`head`) - what the card says it does."
    named = set(re.findall(r'\{(\w+)\}', str((act or {}).get('head') or '')))
    has = lambda f: any(str((p or {}).get(k) or '').strip() for k in (f['key'], f.get('id')) if k)      # ...by its name, or its id
    return [f['key'] for f in (act or {}).get('fields') or [] if f['key'] in named and not has(f)]
def choice_ok(f: dict, v) -> bool: return f.get('type') != 'choice' or str(v) in {str(c['value']) for c in f.get('choices') or []}
def label_of(f: dict, v) -> str:
    "Choice `v` of field `f` as its card names it, with its value (`Anyone` (PUBLIC)) - a field that is no choice by no value: what it holds is never echoed."
    c = next((c for c in f.get('choices') or [] if str(c['value']) == str(v)), None)
    return f"{c.get('label') or c['value']} ({c['value']})" if c else 'its saved default'


def with_defaults(p: dict, conf: dict) -> dict:
    """An agent's proposal, its unnamed choices filled: the connection's own default (`default_<key>` on its card, set under Connections),
    else the catalogue's. What the agent named stays - the card shows the result, and the owner may change it before pressing."""
    act = action_for((p or {}).get('type'), p)
    if not act: return p
    mine = lambda f: (conf or {}).get(f'default_{f["key"]}')
    fill = {f['key']: mine(f) if mine(f) not in (None, '') and choice_ok(f, mine(f)) else f.get('default') for f in act['fields'] if f.get('setting') or f.get('default')}
    return {**{k: v for k, v in fill.items() if v not in (None, '')}, **{k: v for k, v in p.items() if v not in (None, '')}}


def owner_edits(p: dict, fields: dict) -> dict:
    """The owner's changes on the card, at the press: only the fields its act declares editable (never the tool, the connection or a path) -
    a choice only among its own values, a line of words (a title, labels) as he left it. Anything else is refused, not dropped - the owner
    pressed for what the card said."""
    act = action_for((p or {}).get('type'), p)
    if not fields: return p
    if not act: raise ValueError('this step has no card to change it on')
    out = dict(p)
    for k, v in fields.items():
        f = field(act, k)
        if not (f and f.get('edit')) or f['type'] in ('text', 'image', 'files', 'people'): raise ValueError(f'{k} cannot be changed on this card')
        if not choice_ok(f, v): raise ValueError(f'{v!r} is not one of the choices for {f["label"]}')
        # ...an emptied line goes empty only where the act may go without it: an issue with no title is no issue
        if f['type'] == 'line' and not (v := str(v or '').strip()) and not f.get('optional'): raise ValueError(f'{f["label"]} cannot be empty')
        out[k] = v
    return out
