"""Channel connectors - the cards on the Connections tab: Outlook mail + Microsoft Teams
(Graph, app-only client credentials) and GitHub (fine-grained PAT). test_connector is a
live probe (token/chat-read/repo-discovery); poll_channels is the scheduled ingest that
funnels mail and chats through the same triage as everything else. Credentials left blank
fall back to AZURE_TENANT_ID / AZURE_CLIENT_ID / AZURE_CLIENT_SECRET env vars.
"""
import base64, contextlib, contextvars, hashlib, json, math, os, queue, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from datetime import datetime, timedelta
from loguru import logger

from . import agentmarket, decide, meetings, msauth, net, remotemcp, spawn, teamsweb
from .timewords import plural
from . import shipped
requests = net      # pooled Session + (connect, read) timeouts; the name keeps patches of channels.requests.get biting
from .github import _h as gh_headers, list_accessible_repos
from .ingest import edited_words, ingest_message, rev_id, seen_before
from .counsel import is_invite
from .llm import AI_TYPES        # every brain picker and every brain Test read the one list
from .inboxes import TYPES as INBOXES      # helpdesks and the newer project tools: one road (inboxes.py)
# THIS RUN OF TASKUARY CAME UP: a connector's LastError stamped before it is last session's, not yet retried (evening.sources)
BOOT = datetime.now().isoformat(sep=' ', timespec='seconds')

GRAPH = 'https://graph.microsoft.com/v1.0'
MAIL_SELECT = ('id,subject,from,replyTo,toRecipients,ccRecipients,receivedDateTime,sentDateTime,bodyPreview,body,'
               'conversationId,webLink,hasAttachments,isRead,inferenceClassification,flag,internetMessageId')
# ...and the same thing without the one field that carries the weight. A folder page LISTS; the
# bodies come back afterwards (_mail_bodies) for the mail that survives the policy, so a flood
# sender's twenty thousand characters are never pulled across the wire for a row nobody opens.
MAIL_LIST_SELECT = ','.join(f for f in MAIL_SELECT.split(',') if f != 'body')
# ...and the field that says where the sender's own words END. uniqueBody is the part of the body
# unique to THIS message - the mailbox drawing the line that everything else has to guess at from
# text, which on a forwarded mail is what buried Ray's one-sentence ask (TQ-0665). It rides in the
# $select the bodies already come back on: no extra request, and never in a LISTING, where the whole
# point is to carry no weight.
# ...and the HEADERS, on the same fetch: Auto-Submitted, X-Auto-Response-Suppress, List-Unsubscribe and their kin are
# the only things allowed to say a mail is an auto-reply or came from a system or a list before a model has read it
# (autoreply.from_headers, categories.header_class). Graph returns them only when asked for by name (2026-10-11).
MAIL_BODY_SELECT = 'id,body,uniqueBody,internetMessageHeaders'
MAIL_FULL_SELECT = MAIL_SELECT + ',uniqueBody,internetMessageHeaders'
BODY_BATCH = 20              # Graph's $batch ceiling
BODY_RETRIES = 3             # a throttled body is asked again this many times before the folder waits for the next poll


def _cfg(c): return json.loads(c.get('ConfigJson') or '{}')


def _addrs(rows) -> list:
    """The addresses off a Graph recipient list. Triage needs to know whether the mailbox is
    on the To line or merely in Cc - being copied on other people's work is not an assignment."""
    return [a for a in ((r.get('emailAddress') or {}).get('address') or '' for r in rows or []) if a]


def graph_creds(store, c):
    """Effective Graph credentials for a connector: its own (a tenant app, or its own Microsoft sign-in), else the Outlook
    card of the SAME account (_outlook_for), else the AZURE_* env vars (in graph_token).
    Returns (cfg, secret, borrowed_from_outlook). `_cid` is whose secret this is, so a rotated refresh token is saved on
    the right card; `_kind` whose sign-in it is, so a lapse names the card to sign in on."""
    cfg, sec = _cfg(c), c.get('Secret')
    own = {**cfg, '_cid': c.get('ConnectorId'), '_kind': c['Type']}
    if c['Type'] == 'outlook' or (sec and (cfg.get('client_id') or cfg.get('auth') == 'user')): return own, sec, False
    o = _outlook_for(store, c)
    if not o: return own, sec, False
    ocfg = _cfg(o)
    out = {**ocfg, **{k: v for k, v in cfg.items() if v}, '_cid': o['ConnectorId'], '_kind': 'outlook'}
    # the same person's Outlook sign-in, asked for chats: one sign-in, two tokens (msauth.access_token keys on the scope)
    # ...and a Planner card the same sign-in for tasks - granted only where the company's app lists Tasks.Read (msauth.refresh says so)
    if ocfg.get('auth') == 'user':
        out |= {'auth': 'user', '_scope': msauth.PLANNER if c['Type'] == 'ms_planner' else msauth.TEAMS_CHAT, '_for': c['Type']}
    return out, sec or o.get('Secret'), True


def _outlook_for(store, c):
    """The Outlook card a Teams card with no credentials of its own may read through: the one signed in as the account
    its sources name, or a tenant app reading mailboxes on that account's domain. Never simply the first Outlook card -
    with two Microsoft accounts that is another tenant's, and its token reads nobody's chats here. A Teams card naming no
    account yet - or one on a domain no mailbox shows - borrows only a tenant app that is the ONLY Outlook card: one
    organisation, nothing to choose between (the install that ran on one tenant app before there could be two)."""
    cards = [o for o in store.connectors_by_type('outlook', with_secret=True) if _cfg(o).get('client_id') or o.get('Secret')]
    ups = {str(s['Address']).lower() for s in store.list_sources(active_only=False) if s.get('Channel') == 'teams'
           and '@' in str(s.get('Address') or '') and s.get('ConnectorId') in (None, c.get('ConnectorId'))}
    def boxes(o): return {str(s['Address']).lower() for s in store.list_sources(active_only=False)
                          if s.get('Channel') == 'email' and s.get('ConnectorId') == o['ConnectorId'] and s.get('Address')}
    dom = lambda a: a.rpartition('@')[2]
    # a Planner card reads through the one Microsoft account there is - or, with two, the one its `user` names
    if c.get('Type') == 'ms_planner':
        want = str(_cfg(c).get('user') or '').lower()
        hit = [o for o in cards if want and want in {str(_cfg(o).get('account') or '').lower(), *boxes(o)}]
        return (hit or (cards if len(cards) == 1 else [None]))[0]
    for o in cards if ups else ():
        k = _cfg(o)
        if k.get('auth') == 'user' and str(k.get('account') or '').lower() in ups: return o
        if k.get('auth') != 'user' and {dom(a) for a in boxes(o)} & {dom(a) for a in ups}: return o
    return cards[0] if len(cards) == 1 and _cfg(cards[0]).get('auth') != 'user' else None


def graph_token(cfg: dict, secret: str = None, scope: str = '') -> str:
    """An access token for Graph. Two roads: the card's owner signed in with their own account
    (auth=user: the secret is a refresh token, msauth turns it into access tokens) or a tenant
    app registration (client credentials, app-only). The callers cannot tell them apart.
    `scope`: another Microsoft API than Graph on the same sign-in (Power BI's, apireads.py)."""
    if (cfg or {}).get('auth') == 'user':
        from . import msauth
        return msauth.access_token({**cfg, '_scope': f'offline_access {scope}'} if scope else cfg, secret)
    tid = cfg.get('tenant_id') or os.getenv('AZURE_TENANT_ID')
    cid = cfg.get('client_id') or os.getenv('AZURE_CLIENT_ID')
    sec = secret or os.getenv('AZURE_CLIENT_SECRET')
    if not (tid and cid and sec):
        raise RuntimeError('need tenant_id + client_id + a secret (or AZURE_* env vars on the server)')
    scope = scope or 'https://graph.microsoft.com/.default'
    def mint():
        r = requests.post(f'https://login.microsoftonline.com/{tid}/oauth2/v2.0/token', timeout=20,
                          data={'client_id': cid, 'client_secret': sec, 'grant_type': 'client_credentials', 'scope': scope})
        if r.status_code != 200: raise RuntimeError(f'token failed ({r.status_code}): {r.text[:300]}')
        j = r.json()
        return j['access_token'], j.get('expires_in')
    # the secret's hash is in the key so a rotated secret mints fresh instead of riding the old token out
    return net.token(('graph', tid, cid, scope, hashlib.sha256(sec.encode()).hexdigest()), mint)


def github_discover(store, c: dict, actor='owner') -> dict:
    """A PAT is ALL the config: authenticate, list reachable repos, add each as a source
    (they become the Board's repo choices) and write the repo map into SOUL.md."""
    tok = c.get('Secret')
    if not tok: raise RuntimeError('no PAT saved yet - paste one under Sign-in')
    u = requests.get('https://api.github.com/user', headers=gh_headers(tok), timeout=20)
    u.raise_for_status()
    # who the PAT is: kept on the card so About you can say it without another API call
    login = u.json().get('login')
    if login:
        try: cfg0 = json.loads(c.get('ConfigJson') or '{}')
        except ValueError: cfg0 = {}
        if cfg0.get('login') != login: store.merge_connector_config(c['ConnectorId'], {'login': login})
    repos = list_accessible_repos(tok)
    # only THIS card's repos (and unowned ones): a second GitHub card's repos are another token's to keep or drop
    have = {s['Address']: s for s in store.list_sources(active_only=False)
            if s['Channel'] == 'github' and s.get('ConnectorId') in (None, c['ConnectorId'])}
    alone = len(store.connectors_by_type('github')) <= 1
    added = 0
    for rp in repos:
        s = have.get(rp['full_name'])
        if not s:
            store.save_source({'Channel': 'github', 'Address': rp['full_name'], 'ConnectorId': c['ConnectorId'],
                               'Active': 1, 'Owner': 'discovered', 'ConfigJson': json.dumps({'private': rp.get('private', False)})}, actor)
            added += 1
        else:
            # public or private is what the auto-dispatch picker warns on, so a repo discovered
            # before the flag existed learns it now - its pickers untouched
            try: gc = json.loads(s.get('ConfigJson') or '{}')
            except ValueError: gc = {}
            if gc.get('private') != rp.get('private', False):
                store.merge_config('source', s['SourceId'], {'private': rp.get('private', False)})
    # a repo the CURRENT token cannot see is REMOVED: the list is what this token reaches, period
    # (owner's call - a fine-grained PAT scoped to one repo sat over 57 rows another token had
    # found). A repo the token covers again later is rediscovered with fresh pickers.
    seen = {rp['full_name'] for rp in repos}
    gone = 0
    for name, s in have.items():
        # an unowned row may be another card's from before rows had owners: dropped only when this is the one card
        if name not in seen and (s.get('ConnectorId') == c['ConnectorId'] or alone):
            store.delete_source(s['SourceId']); gone += 1
    from .docsync import sync_connections, update_repo_map
    from .llm import build_llm
    try: llm = build_llm(store, job='triage')
    except Exception: llm = None
    update_repo_map(store, repos, actor, tok=tok, llm=llm)
    sync_connections(store, actor)
    return {'login': u.json().get('login'), 'repos': len(repos), 'added': added, 'unreachable': gone}


def _slack(tok, method, post=False, **params):
    url = f'https://slack.com/api/{method}'
    hdr = {'Authorization': f'Bearer {tok}'}
    # write methods (conversations.mark) are POST-only; the read ones are happy either way
    r = requests.post(url, data=params, timeout=20, headers=hdr) if post \
        else requests.get(url, params=params, timeout=20, headers=hdr)
    r.raise_for_status()
    j = r.json()
    if not j.get('ok'): raise RuntimeError(f"slack {method}: {j.get('error')}")
    return j


ACTOR_DISCOVER = 'connector-test'


from .say import TROUBLE, failure, plain_failure      # ONE ROAD FOR A FAILURE'S WORDS (say.py): a card's Test, the bell, the evening report

def plain_error_text(raw, signin: bool = False) -> str:
    """A stored LastError (kept raw for problems.lapsed) in the words a fresh Test failure gets - '' for none."""
    return plain_failure(RuntimeError(raw), signin) if raw else ''

def _ms_signin(c: dict) -> bool:
    from .msauth import is_user
    try: return c.get('Type') in ('outlook', 'teams') and is_user(_cfg(c))
    except ValueError: return False

def card_error(c: dict) -> str:
    """A card's last error in words - the one road the card, the bell and the evening report read it by."""
    return plain_error_text(c.get('LastError'), _ms_signin(c))

def card_trouble(c: dict, st: str = '') -> dict | None:
    """What stands in this card's way, for the note at its top: {kind, title, line} - None when nothing does. `st` is its state
    (connectorcatalog.state): a sign-in the system turned down is 'signin' whatever words its refusal came in."""
    if not c.get('LastError') and st != 'signed_out': return None
    kind, line = failure(RuntimeError(str(c.get('LastError') or '')), _ms_signin(c)) if c.get('LastError') else ('signin', '')
    if st == 'signed_out' and kind in ('key', 'other', 'signin'): kind = 'signin'
    return {'kind': kind, 'title': TROUBLE[kind], 'line': line}

class DraftStore:
    """The store as a card's Test sees it while the values on screen are not saved yet (2026-10-30, the owner: "a connection's Test can
    try the values on screen"): this one connector reads as its saved row with the draft over it - each probe below reads the row again
    by itself - and nothing about it is written back. Its last error, its config and its sources stay as they were until Save."""
    def __init__(self, store, cid: int, draft: dict):
        self._store, self._cid, self._draft = store, int(cid), draft or {}
    def __getattr__(self, name): return getattr(self._store, name)
    def get_connector(self, cid, *a, **k):
        c = self._store.get_connector(cid, *a, **k)
        if not c or int(cid) != self._cid: return c
        c = dict(c)
        over = self._draft.get('config')
        if isinstance(over, dict):
            # a write-only key left empty on screen keeps the saved one, as Save itself does (guard.keep_write_only)
            cfg = {**_cfg(c), **{k: v for k, v in over.items() if v not in (None, '')}}
            c['ConfigJson'] = json.dumps(cfg)
        if self._draft.get('secret'): c['Secret'] = self._draft['secret']
        return c
    def touch_connector(self, cid, *a, **k):
        if int(cid) != self._cid: return self._store.touch_connector(cid, *a, **k)
    def set_connector_config(self, cid, *a, **k):
        if int(cid) != self._cid: return self._store.set_connector_config(cid, *a, **k)
    def merge_connector_config(self, cid, *a, **k):
        if int(cid) != self._cid: return self._store.merge_connector_config(cid, *a, **k)


def fill_card(store, cid: int, put: dict):
    """An agent's plain values onto a card not set up yet. NEVER ONE THAT HOLDS A SECRET: a new address under a saved password would send it there."""
    from .build import secretish
    c = store.get_connector(cid, with_secret=True)
    if not c: raise ValueError('there is no connection with that connector_id')
    if not isinstance(put, dict) or any(isinstance(v, (dict, list)) for v in put.values()): raise ValueError('fields is {"box": "value"}, one plain value a box')
    if (hid := [k for k in put if secretish(k)]): raise ValueError(f"{', '.join(hid)} is a secret: the owner types it on the card. Nothing was saved")
    if c.get('Active') or c.get('Secret') or any(v and secretish(k) for k, v in _cfg(c).items()):
        raise ValueError(f"{c.get('Name')} is already set up, or holds a secret: its boxes are changed by the owner on the card. Nothing was saved")
    store.merge_connector_config(cid, {str(k): v if v is None else str(v) for k, v in put.items()})
    store.audit('connector', cid, 'fill', 'agent', detail={'fields': sorted(map(str, put))})


def run_connection(cfg):
    '{"connector_id": 12, "fields": {"client_id": "..."}} - does this connection work: its own Test. One that is off or needs him to sign in is its Connect card. fields: plain values for the boxes of a card not set up yet; a secret is typed by the owner on the card'
    from .connectorcatalog import signed_out
    store, cid = cfg['_store'], int(cfg['connector_id'])
    if (put := cfg.get('fields')): fill_card(store, cid, put)
    got = test_connector(store, cid); c = store.get_connector(cid) or {}
    if got.get('ok'): return f"{c.get('Name')} is connected", str(got.get('detail') or '')
    e = RuntimeError(str(got.get('error') or c.get('LastError') or 'its Test failed'))
    if signed_out(c): e.status = 401
    raise e


def test_connector(store, cid: int, draft: dict | None = None) -> dict:
    """Live credential + access probe; the result (or failure) lands on the connector row - except a `draft` Test of the values on
    screen ({config, secret}), which lands nowhere (DraftStore)."""
    if draft: store = DraftStore(store, cid, draft)
    c = store.get_connector(cid, with_secret=True)
    if not c: raise ValueError('connector not found')
    cfg, t0, extra = _cfg(c), time.time(), {}
    try:
        if c['Type'] == 'teams' and teamsweb.personal(c):          # Teams free: no API, the card's browser reads it (teamsweb.py)
            detail = teamsweb.probe(c)
        elif c['Type'] in ('outlook', 'teams'):
            gcfg, gsec, borrowed = graph_creds(store, c)
            own = bool(c.get('Secret') and (cfg.get('client_id') or cfg.get('auth') == 'user'))
            if c['Type'] == 'teams' and not (own or borrowed or os.getenv('AZURE_CLIENT_ID')):
                raise RuntimeError('not signed in - press Sign in with Microsoft on this Teams card (admins: a tenant app - '
                                   'tenant_id + client_id + client secret under Admin?), or name your account under Sources '
                                   'to read through the Outlook card signed in as it')
            tok = graph_token(gcfg, gsec)
            detail = (f"signed in as {gcfg.get('name') or gcfg.get('account')} ({gcfg.get('account')})" if gcfg.get('auth') == 'user'
                      else 'Graph token OK' + ('' if own else
                                               " (using the Outlook connector's credentials)" if borrowed
                                               else ' (using server env credentials)'))
            if c['Type'] == 'outlook':
                # the calendar rides the same app: one more permission, and the card says whether it is there
                try:
                    from . import calendar as cal
                    from datetime import datetime as _dt, timedelta as _td
                    boxes = [x['Address'] for x in store.list_sources() if x.get('Channel') == 'email' and x.get('Address')]
                    if boxes:
                        n = len(cal.outlook_events(gcfg, gsec, boxes[:1], _dt.now(), _dt.now() + _td(days=7), cal.tz_of(store)))
                        detail += f' · calendar read OK ({n} events in the next 7 days)'
                except Exception as e:
                    detail += f' · calendar: {str(e)[:160]}'
            if c['Type'] == 'teams':
                # this card's own account first: with two Teams cards the first source anywhere is the other one's
                srcs = [s for s in store.list_sources(active_only=False) if s['Channel'] == 'teams' and '@' in (s['Address'] or '')
                        and s.get('ConnectorId') in (None, c['ConnectorId'])]
                src = next((s for s in srcs if s.get('ConnectorId') == c['ConnectorId']), None) or next(iter(srcs), None)
                if src:
                    # probe the road the POLLER takes, or a green card means nothing
                    since7 = _utc(datetime.now() - timedelta(days=7))
                    msgs = (_teams_user_delta(tok, since7, cap=100) if gcfg.get('auth') == 'user'
                            else _teams_delta(tok, src['Address'], since7, cap=100))
                    people = {(((m.get('from') or {}).get('user') or {}).get('displayName'))
                              for m in msgs if ((m.get('from') or {}).get('user'))}
                    detail = (f"chat read OK for {src['Address']} - {plural(len(msgs), 'message')} in the last 7 days across "
                              f"{plural(len({m.get('chatId') for m in msgs}), 'chat')}, {plural(len(people - {None}), 'person', 'people')}")
                else:
                    detail += ' - add a Teams source (user UPN) to probe chat access'
        elif c['Type'] == 'github':
            d = github_discover(store, c)
            detail = (f"authenticated as {d['login']} · {d['repos']} repos reachable · {d['added']} new sources"
                      + (f" · {d['unreachable']} removed (this token cannot see them)" if d.get('unreachable') else '')
                      + ' · repo map written to SOUL.md')
        elif c['Type'] == 'slack':
            if not c.get('Secret'): raise RuntimeError('no bot token saved - paste an xoxb- token under Sign-in')
            a = _slack(c['Secret'], 'auth.test')
            detail = f"authenticated as {a.get('user')} in {a.get('team')}"
            # its own workspace, kept: its members are known like Teams' own organisation (slack_own_team)
            if a.get('team_id'): store.merge_connector_config(c['ConnectorId'], {'team_id': str(a['team_id']), 'team_name': str(a.get('team') or '')})
            src = next((s for s in store.list_sources(active_only=False) if s['Channel'] == 'slack'), None)
            if src:
                _slack(c['Secret'], 'conversations.history', channel=src['Address'], limit=1)
                detail += f" · channel read OK for {src['Address']}"
            else:
                detail += ' - add a channel ID under Sources to probe reads'
        elif c['Type'] in ('gmail', 'imap'):
            from .imapmail import test_imap
            detail = test_imap(store, store.get_connector(c['ConnectorId'], with_secret=True))
        elif c['Type'] in ('slack_bot', 'teams_bot'):
            from . import assistant_bots
            detail = assistant_bots.test_connection(c)
        elif c['Type'] == 'telegram':
            from .messengers import tg_test
            detail = tg_test(store, store.get_connector(c['ConnectorId'], with_secret=True))
        elif c['Type'] == 'whatsapp':
            from .messengers import wa_test
            detail = wa_test(store, store.get_connector(c['ConnectorId'], with_secret=True))
        elif c['Type'] == 'imessage':
            from .imessage import test as imessage_test
            detail = imessage_test(store, c)
        elif c['Type'] in RESEARCH:
            # a real call, not a key-shape check: these all fail the same way (401) and the
            # owner should find that out here rather than from an empty report on Monday
            from .reports import REGISTRY, pair, resolve_cfg
            probe = ({'url': 'https://example.com'} if c['Type'] in PAGE_READERS
                     else {'actor': 'apify~hello-world'} if c['Type'] == 'apify'
                     else {'query': 'taskuary local-first ai task hub', 'num': 1})
            head, _body = pair(REGISTRY[c['Type']](resolve_cfg(store, {**probe, 'type': c['Type'], 'max_rows': 1, 'connector_id': cid})))
            detail = f'{c["Type"]} answered: {head}'
        elif c['Type'] in ('jira', 'asana', 'monday', 'clickup', 'todoist'):
            from . import pm
            detail = pm.test(store, store.get_connector(c['ConnectorId'], with_secret=True))
        elif c['Type'] in ('gitlab', 'azdo', 'linear', 'trello', 'notion', 'discord', 'sentry', 'pagerduty'):
            from . import devtools
            detail = devtools.test(store, store.get_connector(c['ConnectorId'], with_secret=True))
        elif c['Type'] in INBOXES:
            from . import inboxes
            detail = inboxes.test(store, store.get_connector(c['ConnectorId'], with_secret=True))
        elif c['Type'] in CHAT_SERVERS:
            from . import chatservers
            detail = chatservers.test(store, store.get_connector(c['ConnectorId'], with_secret=True))
        elif c['Type'] == 'mssql':
            from .mssql import test as mssql_test
            conn_cfg = _cfg(c)
            if c.get('Secret'): conn_cfg.setdefault('password', c['Secret'])
            r = mssql_test(conn_cfg)
            if not r['ok']: raise RuntimeError(r['error'])
            detail = f"connected · {r['version']} · db {r['database']}"
        elif c['Type'] == 'database':
            from .db import test as db_test
            from .reports import database_connection
            r = db_test(database_connection(store, cid))
            if not r['ok']: raise RuntimeError(r['error'])
            detail = r['detail']
        elif c['Type'] in ('aws', 'azure'):
            # Test also DISCOVERS: the keys/app are asked what they can see, and every
            # bucket, log group, container and workspace lands under Sources with its own
            # mode picker (report by default - nothing is polled until you say so)
            from .reports import aws_connection, azure_connection
            mod = __import__(f'taskuary.{c["Type"]}', fromlist=['x'])
            conn_cfg = (aws_connection if c['Type'] == 'aws' else azure_connection)(store, cid)
            r = mod.test(conn_cfg)
            if not r['ok']: raise RuntimeError(r['error'])
            detail = r['detail']
            # the same app registration usually reaches the DIRECTORY too, and that is a
            # whole family of reports (people, groups, licences, sign-ins) the card would
            # otherwise never mention - so Test says which of them this app can do
            if c['Type'] == 'azure':
                try:
                    from .azure import test_entra
                    e = test_entra(conn_cfg)
                    detail += ' · ' + (e['detail'] if e['ok'] else f"Entra: {e['error']}")
                except Exception as e:
                    detail += f' · Entra probe failed: {str(e)[:100]}'
            try:
                d = mod.discover(store, conn_cfg, c['ConnectorId'], ACTOR_DISCOVER)
                detail += f" · {d['found']} objects visible, {d['added']} new under Sources"
                # "0 objects visible" alone reads as a broken feature; the hint says which
                # permission is missing, because that is always what an empty result means
                if d.get('hint'): detail += f" — {d['hint']}"
            except Exception as e:
                detail += f' · discovery failed: {str(e)[:120]}'
        elif c['Type'] == 'intacct':
            from .intacct import probe
            from .reports import intacct_connection
            detail = probe(intacct_connection(store, cid))
        elif c['Type'] == 'quickbooks':
            from .quickbooks import probe, connection
            detail = probe(connection(store, cid))
        elif c['Type'] == 'amazon_sp':
            # the Test fills the card's dots - which Amazon APIs these credentials reach - and the card shows them at once
            from .amazon_sp import probe_apis, connection
            detail, apis = probe_apis(connection(store, cid))
            store.merge_connector_config(cid, {'apis': apis}); extra['apis'] = apis
        elif c['Type'] == 'stripe':
            from .stripe import probe, connection
            detail = probe(connection(store, cid))
        elif c['Type'] == 'zoho_invoice':
            from .zoho import probe, connection
            detail = probe(connection(store, cid))
        elif c['Type'] == 'teller':
            from .teller import probe, connection
            detail = probe(connection(store, cid))
        elif c['Type'] == 'simplefin':
            from .simplefin import probe, connection
            detail = probe(connection(store, cid))
        elif c['Type'] == 'alchemy':
            from .alchemy import probe
            from .reports import _card
            detail = probe(_card(store, 'alchemy', 'api_key', cid))
        elif c['Type'] in ('coingecko', 'frankfurter', 'yahoo', 'sec_edgar', 'fred', 'screen',
                           'twelvedata', 'alphavantage', 'finnhub', 'polygon', 'tiingo', 'fmp', 'marketstack', 'eodhd'):
            # every market card probes the same way: one cheap real call, through markets.py's
            # probe_<type> - a keyless card (coingecko/frankfurter/yahoo/sec_edgar/fred/screen)
            # runs with whatever ConfigJson carries; a keyed one resolves its saved api_key first,
            # and a missing one surfaces _need's own "no <Card> API key saved" MarketError as-is
            from . import markets
            from .reports import _card
            detail = getattr(markets, f'probe_{c["Type"]}')(_card(store, c['Type'], 'api_key', cid))
        elif c['Type'] == 'alpaca':
            from . import markets
            from .reports import _card
            detail = markets.probe_alpaca(_card(store, 'alpaca', 'secret_key', cid))
        elif c['Type'] == 'prometheus':
            from .reports import run_prometheus, prometheus_connection
            head, _ = run_prometheus({**prometheus_connection(store, cid), 'query': 'vector(1)', 'max_rows': 1})
            detail = f'query OK ({head}) - build the reports under Reports'
        elif c['Type'] == 'datadog':
            from .reports import datadog_connection
            dd = datadog_connection(store, cid)
            site = (dd.get('site') or 'datadoghq.com').strip()
            r = requests.get(f'https://api.{site}/api/v1/validate', timeout=20,
                             headers={'DD-API-KEY': dd.get('api_key') or ''})
            if r.status_code != 200 or not r.json().get('valid'):
                raise RuntimeError(f'Datadog rejected the API key ({r.status_code})')
            detail = f'API key valid on {site}' + ('' if dd.get('app_key') else ' - add the application key for monitor reads')
        elif c['Type'] == 'winrm':
            host = cfg.get('host')
            if not host: raise RuntimeError('no host set - enter the machine name (e.g. NWWEB01)')
            from .reports import winrm_argv
            argv, env = winrm_argv(host)
            p = spawn.run(argv, env=env, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=60)
            if p.returncode != 0:
                raise RuntimeError((p.stderr or p.stdout or 'WinRM unreachable')[:400]
                                   + ' - if this is a box you RDP into, PS remoting may need enabling: '
                                     'run Enable-PSRemoting -Force on it once (elevated)')
            detail = f"remote run OK on {(p.stdout or '').strip() or host} (your Windows credentials)"
        elif decide.is_decision(c['Type']):
            # not llm.test_ai: that asks for a completion, and a decision model has no completions. One
            # real typed question is the only proof the key works.
            detail = decide.test(c)
            if c['Type'] in AI_TYPES:   # ...a card that also writes (SubQ) proves its chat model on the same press
                from .llm import test_ai
                detail += f'; {test_ai(store, cid)}'
        elif c['Type'] in AI_TYPES:
            from .llm import test_ai
            detail = test_ai(store, cid)
        elif c['Type'] == 'robinhood':
            from . import robinhood
            detail = robinhood.test(store, c)
        elif c['Type'] in ('bluesky', 'mastodon'):
            # whoami, like LinkedIn: the one call that proves the credential AND comes back
            # with something the owner recognises. Posting would be a strange thing for Test.
            from .reports import REGISTRY, resolve_cfg
            rtype = f"{c['Type']}_me"
            out = REGISTRY[rtype](resolve_cfg(store, {'type': rtype, 'connector_id': cid}))
            row = (out.get('rows') or [{}])[0]
            detail = (f"signed in as {row.get('handle') or '?'}"
                      f" - {row.get('followers')} followers, {row.get('posts')} posts")
        elif c['Type'] == 'linkedin':
            # whoami, which is the one call that proves the token AND returns something the
            # owner recognises - a post would be a strange thing for a Test button to do.
            # THIS card's token (a second LinkedIn card tested the first one's), and the member it
            # names: unpacking the rows/columns dict as (head, body) said "LinkedIn answered: rows".
            from . import linkedin
            from .reports import resolve_cfg
            conf = resolve_cfg(store, {'type': 'linkedin_me', 'connector_id': cid})
            me = linkedin.whoami(conf)
            left = linkedin.days_left(conf)
            detail = (f"signed in as {me.get('name') or me.get('sub') or 'your LinkedIn member'}"
                      + (f" ({me['email']})" if me.get('email') else '')
                      + (f' - the token lasts {left} more days' if left is not None else ''))
        elif c['Type'] == 'reason_network':
            from . import reasonnet
            detail = reasonnet.test()
        elif c['Type'] == 'agent_desktop':
            from . import agentdesktop
            detail = agentdesktop.test()
        elif (road := remotemcp.road(c['Type'])):    # a vendor's MCP server / a video skill
            detail = road.test(store, c['Type'], cid=cid)
        elif c['Type'] == 'kling':
            from . import videotools
            detail = videotools.test_kling(c)
        elif c['Type'] in agentmarket.PROVIDERS:       # an Agent tools card: its key against the provider's own account
            detail = agentmarket.test(store, c)
        elif c['Type'] in READS:
            from . import apireads
            detail = apireads.test(store, c)                       # its one cheap GET (apireads.json `probe`)
        elif c['Type'] == 'obsidian':
            from . import obsidian
            detail = obsidian.test(store, c)                        # the vault folder is there and holds notes
        elif c['Type'] == 'dynamodb':
            from . import aws
            from .reports import _card
            head, _ = aws.run_dynamodb({**_card(store, 'dynamodb', 'secret_access_key', cid), 'max_rows': 1})
            detail = f'DynamoDB answered: {head}'
        elif c['Type'] in NOSQL:
            from . import nosql
            detail = nosql.test(store, c)                          # its cheapest read: the collections, the key count, RETURN 1
        elif c['Type'] in DB_ENGINES:
            # SELECT 1 through the real driver: a card that cannot reach the server, or is missing
            # its driver, says so here rather than in a scheduled report nobody is watching
            from . import databases
            from .reports import _card
            cfg = _card(store, c['Type'], 'password', cid)
            head, _body = databases.runner(c['Type'])({**cfg, 'query': databases.PROBE.get(c['Type'], 'SELECT 1'), 'max_rows': 1})
            detail = f"{c['Type']} answered: {head}"
        elif c['Type'] == 'sharepoint':
            from . import sharepoint
            detail = sharepoint.test(store, c)
        elif c['Type'] == 'google_sheets':
            from . import sheets
            detail = sheets.test(store, c)
        elif c['Type'] == 'knowledge':
            from . import knowledge
            detail = knowledge.test(store, c)
        elif c['Type'] == 'handbook':
            # the Company Hub is Taskuary's own store - nothing to reach, so its Test says what it holds rather than failing for want of a branch
            n = store.lore_count()
            detail = f"kept here in Taskuary, nothing to reach · {plural(n['posts'], 'live post')} in {plural(n['topics'], 'topic')}"
        elif c['Type'] in ('smb_file', 'sftp'):
            from . import files
            detail = files.test_smb(store, c) if c['Type'] == 'smb_file' else files.test_sftp(store, c)
        elif c['Type'] in ('gemini_stt', 'groq_stt', 'openai_stt', 'deepgram', 'elevenlabs_stt', 'stt_server', 'tinyasr', 'local_whisper',
                           'assemblyai', 'speechmatics', 'gladia', 'azure_speech', 'amazon_transcribe'):
            from . import voice
            detail = voice.test(store, store.get_connector(cid, with_secret=True))   # a second of silence through the real endpoint
        elif c['Type'] in ('openai_image', 'azure_openai_image', 'xai_image', 'image_server',
                           'gemini_image', 'stability_image', 'openrouter_image', 'replicate_image', 'runway_image'):
            from . import images
            detail = images.test(store, store.get_connector(cid, with_secret=True))  # one small square through the real endpoint
        elif c['Type'] in meetings.KEYED:
            detail = meetings.check(store, c)
        else:
            raise RuntimeError(f"no test for connector type '{c['Type']}'")
        if meetings.on(c) and c['Type'] not in meetings.KEYED: detail += ' · ' + meetings.check(store, c)
        store.touch_connector(cid)
        out = {'ok': True, 'ms': int((time.time() - t0) * 1000), 'detail': detail, **extra}
        if c['Type'] == 'imessage':
            # the read succeeded, but the send card still needs to name the host macOS will list
            from .imessage import setup_info
            out['setup'] = setup_info('ready', None)
        return out
    except Exception as e:
        from . import deps
        e = deps.missing(e, c.get('Name') or c['Type']) or e        # a missing package said as one, whichever card's import met it
        store.touch_connector(cid, str(e))
        out = {'ok': False, 'ms': int((time.time() - t0) * 1000), 'detail': (said := failure(e))[1], 'kind': said[0], 'title': TROUBLE[said[0]]}
        # a failure the owner fixes in the OS (macOS privacy consent) carries the structured
        # half too - which pane, which host - so the card can offer the button, not a paragraph
        if getattr(e, 'setup', None): out['setup'] = e.setup
        # ...and a failure that is only a missing package carries the package, so the card offers
        # Install rather than a pip command the owner has to take somewhere else (deps.py)
        if getattr(e, 'package', None):
            can, why = deps.can_install()
            out['install'] = {'package': e.package, 'name': deps.pip_name(e.package), 'can': can, 'why': why}
        return out


_DROP = re.compile(r'(?is)<(script|style|head)[^>]*>.*?</\1>')
_BLOCK = re.compile(r'(?i)<br\s*/?>|</(p|div|tr|li|h[1-6]|blockquote|table)>')

# A shared document arrives as a BUTTON: "Open" whose href is the sheet. Stripping the tag kept the word and lost the sheet,
# so a link keeps its address beside its words: "Outstanding bills (https://docs.google.com/...)" - in brackets the tag strip below
# leaves alone. EVERY LINK, not only a known document's (the owner, 2026-11-09, TQ-1370: "every link in every email of course" - a
# reply asked the sender to resend a link to a Google page that was in her mail all along, because only its words reached the drafter).
# A Safe Links or google.com/url wrapper is unwrapped to the real address. A web page is still read only on request (linkdocs), so an
# address in the text is never a click. `every=False`: a document's address only - a fetched web page's own text, a sent copy compared.
_A = re.compile(r'''(?is)<a\b[^>]*?\bhref\s*=\s*["']([^"']+)["'][^>]*>(.*?)</a>''')
_HREF = re.compile(r'(?i)(https?://|mailto:)')

def _keep_link(m, every=True, pics=False):
    from html import unescape
    from .linkdocs import is_doc_link, _unwrap
    href, inner = unescape(m.group(1)).strip(), m.group(2)
    words, real = unescape(inner), _unwrap(href)
    # ...a link around nothing but a picture names nothing - until the pictures are read as stand-ins ("[image: ...] (address)")
    said = bool(re.sub(r'<[^>]+>', '', words).strip()) or (pics and bool(_IMG.search(inner)))
    keep = href not in words and real not in words and len(href) <= 2048 and (is_doc_link(href) or (every and said and bool(_HREF.match(real))))
    return f' {inner} ({real if every else href}) ' if keep else f' {inner} '   # spaced, as the tag strip spaced it


def mail_links(html, cap: int = 40) -> list:
    """[[words, address]] for the links a mail's HTML puts behind words ("View report"), kept in MailMetaJson `links` for the screens to
    make those words a link again (the owner, 2026-11-03: "hyper links in fyi email like view report are not coming thru"). Since TQ-1370
    the address is in the body's text as well (_keep_link) - linkdocs lists a plain page and reads it only on request, so naming one is
    never a GET on a tracker. Web and mail addresses only; a document's is in the text and not repeated here."""
    from .linkdocs import is_doc_link
    out = []
    for m in _A.finditer(_DROP.sub(' ', html or '')):
        href, words = unescape(m.group(1)).strip(), ' '.join(unescape(re.sub(r'<[^>]+>', ' ', m.group(2))).split())
        if not words or href in words or len(href) > 2048 or not re.match(r'(?i)(https?://|mailto:)', href) or is_doc_link(href): continue
        if [words[:200], href] not in out: out.append([words[:200], href])
    return out[:cap]


def links_meta(html) -> dict:
    "{'links': [[words, address]]} for a message's mail_meta, {} when its HTML puts none behind words - each connector's one line."
    return {'links': ln} if (ln := mail_links(html)) else {}


def kept_links(m: dict | None) -> list:
    """The links a stored message keeps behind words, read back ([[words, address]]) - web and mail addresses only, checked again here
    so nothing else stored there ever becomes one. ONE READER: the screens, the Assistant on an item and - which had none - read_message
    and the agent's context each read MailMetaJson their own way, so "the invoice is at the link" reached an agent as the words alone."""
    try: got = (json.loads((m or {}).get('MailMetaJson') or '{}') or {}).get('links') or []
    except (ValueError, TypeError, AttributeError): return []
    return [[str(w), str(h)] for w, h in (x for x in got if isinstance(x, list) and len(x) == 2) if re.match(r'(?i)(https?://|mailto:)', str(h))]


# A MAIL THAT IS ONLY A PICTURE had no words, so it was stored, triaged and shown as nothing (the owner, 2026-11-03: "in a fyi email where
# entire email was a image it showed nothing"). Its pictures become stand-ins - what the alt says, else the file's name - so triage reads
# something and the screens know what to draw: "[image: ...]" is a picture carried with the mail (cid:, drawn from its attachments),
# "[remote image: ...]" one on the sender's site, which nothing here loads. A 1x1 is a tracking pixel, never a picture.
_IMG = re.compile(r'(?is)<img\b[^>]*>')
_PIXEL = re.compile(r'^\s*[01](?:px)?\s*$')

def _attr(tag, k):
    m = re.search(rf'''(?is)\s{k}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))''', tag)
    return ' '.join(unescape(next(g for g in m.groups() if g is not None)).split()) if m else ''

def _picture(m) -> str:
    t = m.group(0); src = _attr(t, 'src')
    if not src or _PIXEL.match(_attr(t, 'width')) or _PIXEL.match(_attr(t, 'height')): return ' '
    file = '' if src.lower().startswith('data:') else re.sub(r'(?i)^cid:|@.*$', '', src.split('?')[0].rstrip('/').rsplit('/', 1)[-1])
    name, kind = (_attr(t, 'alt') or _attr(t, 'title') or file)[:120], 'remote image' if re.match(r'(?i)(https?:)?//', src) else 'image'
    return f' [{kind}: {name}] ' if name else f' [{kind}] '


def _clean(html, pics=False, every=True):
    """HTML mail -> readable text. Block ends become NEWLINES: collapsing every whitespace
    run (the old behaviour) mashed the reply and the quoted 'From:/Sent:/To:' history into
    one wall of text, which no reader - human or model - could take apart.
    `pics`: its pictures as stand-ins (_picture) - taken only when the words alone come to nothing.
    `every`: every link's address beside its words (_keep_link) - False keeps only a document's."""
    from html import unescape
    src = _DROP.sub(' ', html or '')
    txt = _A.sub(lambda m: _keep_link(m, every, pics), src)
    if pics: txt = _IMG.sub(_picture, txt)
    txt = _BLOCK.sub('\n', txt)
    txt = unescape(re.sub(r'<[^>]+>', ' ', txt))
    txt = re.sub(r'[^\S\n]+', ' ', txt.replace('\xa0', ' '))
    txt = re.sub(r'\n{3,}', '\n\n', re.sub(r' ?\n ?', '\n', txt)).strip()
    return txt if txt or pics or not _IMG.search(src) else _clean(html, True, every)

def _header_marks(m: dict) -> dict:
    """What a Graph message's own headers say: an auto-reply (never triaged) and who sent it before a model has read it."""
    from .autoreply import from_headers, headers, is_bounce
    from .categories import header_mark, header_words
    from . import mailauth
    h = headers(m)
    hm = header_mark(h) or (None, None)
    # a header the parser chokes on is no verdict, never a stalled poll
    try: v = mailauth.verdict((m or {}).get('internetMessageHeaders'), internal=True)
    except Exception as e: v = 'none'; logger.warning(f'mail auth unreadable on {(m or {}).get("id")}: {e}')
    from .unsubscribe import parse as unsub    # a list's own way off it, for the FYI card's Unsubscribe (unsubscribe.py)
    return {**({'auto_reply': True} if from_headers(h) else {}), **({'bounce': True} if is_bounce(h) else {}), **({'sender_class': hm[0], 'header_says': header_words(*hm)} if hm[0] else {}),
            **({'auth': v} if v != 'none' else {}), **({'unsub': u} if (u := unsub(h)) else {})}


def _mail_ids(m: dict) -> dict:
    """A Graph mail's own id and what it answers, kept as an IMAP mail's are (imapmail.mail_ids): a reply finds the task of the mail it answers."""
    from .autoreply import headers
    from .imapmail import ancestry
    return {**({'mid': i[:200]} if (i := (m or {}).get('internetMessageId')) else {}), **({'refs': r[-20:]} if (r := ancestry(headers(m))) else {})}


# Graph's bodyPreview is capped at 255 chars - reading it FIRST truncated every stored mail,
# so the panel (and the agents) only ever saw the opening sentence. Full body wins.
def _body(m): return (_clean((m.get('body') or {}).get('content')) or m.get('bodyPreview') or '')[:20000]

def _own(m):
    """What the sender typed THIS time, as the mailbox marks it (uniqueBody) - or '' when it is not
    worth believing. Graph sometimes hands back the whole conversation here instead of the new part
    (microsoftgraph/msgraph-sdk-php#1576), so it is kept only when it is genuinely SHORTER than the
    body it came from; anything else and triage.split_own finds the cut for itself, as it does for
    IMAP, chat and every channel that has no such field."""
    own = _clean((m.get('uniqueBody') or {}).get('content'))[:20000]
    return own if own and len(own) < len(_body(m)) else ''

# What rode along with the mail. Screenshots of the thing that is broken ARE the ask half the
# time ("see below"), and a text-only funnel threw them away.
ATT_MAX, ATT_BYTES = 12, 12 * 1024 * 1024      # per message: how many, and how big each may be
_SAFE = re.compile(r'[^A-Za-z0-9._-]+')

def save_attachments(store, mid: int, items: list, ext_prefix: str) -> int:
    """Write the bytes to disk and the metadata to the db. Items are Graph fileAttachments;
    anything without contentBytes (an attached mail, a OneDrive link) is recorded WITHOUT a
    path, so the panel can still say it was there and point at the original."""
    import base64
    from .artifacts import attachment_dir
    n = 0
    for i, a in enumerate(items[:ATT_MAX]):
        ext_id = f"{ext_prefix}:{a.get('id') or i}"
        if store.attachment_exists(ext_id): continue
        name = (a.get('name') or f'attachment-{i}')[:120]
        raw = a.get('contentBytes')
        path = None
        if raw:
            try: data = base64.b64decode(raw)
            except Exception: data = b''
            if data and len(data) <= ATT_BYTES:
                f = attachment_dir(mid) / f'{i}-{_SAFE.sub("_", name)}'
                f.write_bytes(data)
                path = str(f)
        store.add_attachment({'MessageId': mid, 'ExternalId': ext_id, 'Name': name,
                              'ContentType': a.get('contentType') or 'application/octet-stream',
                              'Size': int(a.get('size') or 0), 'ContentId': a.get('contentId'),
                              'Inline': 1 if a.get('isInline') else 0, 'Path': path})
        n += 1
    return n


def att_marks(atts) -> dict:
    """What senders.outsider reads off a mail's attachments, kept on its mail_meta: how many files rode on it, and who wrote each mail
    attached whole ('' when it cannot be read - Graph's itemAttachment names nobody without another request, so it is nobody known)."""
    mail = [a for a in atts if a.get('contentType') == 'message/rfc822' or 'itemAttachment' in str(a.get('@odata.type') or '')]
    return {'atts': sum(not a.get('isInline') for a in atts if a not in mail), **({'attached': [str(a.get('from') or '') for a in mail]} if mail else {})}


def wants_attachments(m: dict) -> bool:
    """Fetch this mail's attachments? When Graph says it has some - OR its HTML draws a pasted picture (cid:). Graph's
    hasAttachments is FALSE for a mail whose only attachments are inline, so a screenshot pasted into the body - the
    whole ask, in a "see below" mail - was never fetched and never reached the card (the owner, 2026-09-28: "images
    inline of the email are not coming through")."""
    return bool(m.get('hasAttachments')) or 'cid:' in str((m.get('body') or {}).get('content') or '').lower()


def mail_attachments(tok: str, upn: str, graph_id: str) -> list:
    """One message's attachments from Graph, raw. Called only when the mail says it has some -
    an extra request per mail otherwise, for nothing."""
    r = requests.get(f'{GRAPH}/users/{upn}/messages/{graph_id}/attachments',
                     headers={'Authorization': f'Bearer {tok}'}, timeout=60)
    r.raise_for_status()
    return r.json().get('value', [])


def fetch_mail_attachments(store, mid: int, tok: str, upn: str, graph_id: str) -> int:
    return save_attachments(store, mid, mail_attachments(tok, upn, graph_id), f'graph:{graph_id}')


def images_for_triage(store, items: list) -> list:
    """[(media_type, base64)] for the pictures on a mail, straight from the Graph payload - so
    triage can SEE them. They have to be read before the message row exists: the attachments used
    to be saved after ingest, which meant the one classifying "See below." never saw what was
    below it, and filed a screenshot of a stack trace as informational."""
    from .llm import VISION_BYTES, VISION_MAX, VISION_TYPES
    if str(store.get_setting('vision_enabled') or '1') != '1': return []
    out = []
    for a in items:
        if len(out) >= VISION_MAX: break
        ct = str(a.get('contentType') or '').split(';')[0].lower()
        raw = a.get('contentBytes')
        if ct not in VISION_TYPES or not raw or int(a.get('size') or 0) > VISION_BYTES: continue
        out.append((ct, raw))                    # Graph already hands it over base64-encoded
    return out


def files_for_triage(items: list) -> dict:
    """{'file_text': [...]} - what the documents on a mail SAY (attachtext), read before the row exists for the same reason
    as the pictures above: "please see the attached invoice" is the whole ask, and the total is in the PDF. {} when no
    document rode along, so a mail without one carries nothing new."""
    from . import attachtext
    try: got = attachtext.of_items(items)
    except Exception as e: logger.warning(f'attachment text not read: {e}'); got = []
    return {'file_text': got} if got else {}


def arrive(store, msg: dict, atts: list, llm=None, file_only=False, ext=None) -> dict:
    """ONE ROAD for an arrival and the files that rode on it, whatever brought it (a poll, a bridge, the push API): triage sees its
    pictures and reads its documents before the row exists, then they are kept on that row. Each connector did these three steps
    for itself and the push road did none - so an arrival pushed in with nothing typed said "see the attachment" with none there,
    and was read as nothing to do. ingest_message's own answer.
    ...AND A LINE THAT NAMES A FILE IT DID NOT BRING SAYS SO, as a poller says one it could not read (messengers.unread_note): a picture-only
    line pushed in without it read "see the attachment" over no attachment, and its agent spent three turns searching for the file."""
    from . import ingest
    from .agentchannels import LABEL
    from .messengers import NO_WORDS, unread_note
    if not atts and str(msg.get('body') or '').strip() == NO_WORDS: msg = {**msg, 'body': unread_note(['file'], LABEL.get(ch := msg.get('channel'), ch))}
    out = ingest.ingest_message(store, {**msg, 'images': images_for_triage(store, atts), **files_for_triage(atts)}, llm=llm, file_only=file_only)
    if atts and out.get('message_id') and out['status'] != 'duplicate':
        try: save_attachments(store, out['message_id'], atts, ext or msg['external_id'])
        except Exception as e: logger.warning(f"saving attachments for {msg.get('external_id')} failed: {e}")
    return out


def _local(iso):
    try: return datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone().strftime('%Y-%m-%d %H:%M:%S')
    except ValueError: return iso


# The default folders the chooser treats specially: the Inbox leads, the rest is plumbing it hides.
# Their names are resolved by ASKING for each (/mailFolders/inbox answers with the folder's id)
# rather than read off the listing: `wellKnownName` is a beta-only property, and v1.0 answers a
# $select naming it with 400 "Could not find a property named 'wellKnownName'" - so the folder
# step on the Outlook card failed for every mailbox while the poll beside it worked (2026-10-10).
WELL_KNOWN = ('inbox', 'sentitems', 'deleteditems', 'drafts', 'junkemail', 'outbox',
              'conversationhistory', 'syncissues', 'recoverableitemsdeletions')


def _well_known_ids(tok, upn) -> dict:
    """{folder id: well-known name} for the default folders this mailbox has - one $batch, one
    GET per name. A folder the mailbox lacks answers 404 inside the batch and is simply not
    well-known; a batch that fails altogether leaves every folder ordinary rather than failing
    the chooser, since the listing itself already succeeded."""
    reqs = [{'id': n, 'method': 'GET', 'url': f'/users/{upn}/mailFolders/{n}?$select=id'} for n in WELL_KNOWN]
    try:
        r = requests.post(f'{GRAPH}/$batch', headers={'Authorization': f'Bearer {tok}'}, timeout=30,
                          json={'requests': reqs})
        r.raise_for_status()
        answers = r.json().get('responses', [])
    except (requests.RequestException, ValueError) as e:
        logger.warning(f'mail folders: the well-known names could not be resolved - {e}')
        return {}
    return {x['body']['id']: x['id'] for x in answers
            if x.get('status') == 200 and isinstance(x.get('body'), dict) and x['body'].get('id')}


def mail_folders(tok, upn) -> list:
    """The mailbox's folders, for the card's chooser: id + name, the well-known ones first. Only the
    Inbox was ever read; a rule that files vendor mail into 'Vendors' made that mail invisible here."""
    r = requests.get(f'{GRAPH}/users/{upn}/mailFolders', headers={'Authorization': f'Bearer {tok}'}, timeout=30,
                     params={'$top': 100, '$select': 'id,displayName,totalItemCount'})
    r.raise_for_status()
    names = _well_known_ids(tok, upn)
    skip = set(WELL_KNOWN) - {'inbox'}
    out = []
    for f in r.json().get('value', []):
        # the resolved name first; a listing that does carry wellKnownName (beta) is still read
        wk = (names.get(f.get('id')) or f.get('wellKnownName') or '').lower()
        if wk in skip: continue
        out.append({'id': 'inbox' if wk == 'inbox' else f['id'], 'name': f.get('displayName') or '', 'count': f.get('totalItemCount') or 0, 'well_known': wk})
    out.sort(key=lambda f: (f['id'] != 'inbox', f['name'].lower()))
    return out


def source_folders(s: dict) -> list:
    """Which folders a mailbox source reads - its ConfigJson `folders`, default the Inbox alone."""
    try: fs = json.loads(s.get('ConfigJson') or '{}').get('folders') or []
    except ValueError: fs = []
    return [f for f in fs if f] or ['inbox']


GONE_FOLDER = ("One of the folders this mailbox reads is not in it any more - deleted or moved in Outlook. Choose its folders again "
               "on the card; the rest of its mail is read meanwhile.")


MAIL_BATCH = 500   # one _mail_msgs call; _mail_folder keeps asking until a short batch comes back


def _mail_msgs(tok, upn, since, folder='inbox', cap=MAIL_BATCH, inclusive=False,
               through=None, continuation=None, with_continuation=False):
    """One batch of a folder, OLDEST first: at most `cap` messages received after `since` - or from
    it, with inclusive=True, which is how a failed continuation safely replays its boundary second
    (dedupe drops the repeats). Graph continuation URLs are opaque and are followed verbatim."""
    # folder-scoped - a bare /messages spans every folder including Sent Items, which made
    # the owner's own replies come back through the funnel as inbound work.
    # ...and PAGED: one page of the 25 newest, then a watermark stamped 'now', meant the
    # 26th-newest mail in the window was never asked for again - a busy shared mailbox lost
    # mail every poll with nothing in any log (audit 2026-09-02). Newest-first with a cap had
    # the same hole one size up: the 501st-newest mail of a long absence was never fetched
    # once the watermark moved (PW-006) - so the batch is the OLDEST, and the caller continues.
    url = continuation or f'{GRAPH}/users/{upn}/mailFolders/{folder}/messages'
    bounds = f"receivedDateTime {'ge' if inclusive else 'gt'} {since}"
    if through: bounds += f' and receivedDateTime le {through}'
    params, out = (None if continuation else {
        '$top': 50, '$orderby': 'receivedDateTime asc', '$select': MAIL_LIST_SELECT, '$filter': bounds
    }), []
    seen_urls = set()
    while url and len(out) < cap:
        if url in seen_urls:
            raise RuntimeError(f'Graph repeated mail continuation for {folder}')
        seen_urls.add(url)
        r = requests.get(url, headers={'Authorization': f'Bearer {tok}'}, timeout=30, params=params)
        r.raise_for_status(); j = r.json()
        page = j.get('value') or []
        out += page
        url, params = j.get('@odata.nextLink'), None       # the nextLink carries the filter itself
    if url in seen_urls:
        raise RuntimeError(f'Graph repeated mail continuation for {folder}')
    # A provider page is indivisible: short pages can leave us just below cap before the next
    # full page. Durable callers keep that bounded one-page overshoot and its exact nextLink;
    # the historical list-only helper retains its advertised hard view cap.
    return (out, url) if with_continuation else out[:cap]


def _mail_bodies(tok: str, upn: str, ids: list) -> list:
    """The bodies for mail already listed, twenty at a time through Graph's $batch. A failed
    sub-request is simply a message with no body - _body falls back to the preview the listing
    already carried, which is what the old single-request page would have given a stripped mail."""
    out = []
    for i in range(0, len(ids), BODY_BATCH):
        chunk, tries = ids[i:i + BODY_BATCH], 0
        while chunk:
            r = requests.post(f'{GRAPH}/$batch', timeout=60, headers={'Authorization': f'Bearer {tok}'},
                              json={'requests': [{'id': str(k), 'method': 'GET',
                                                  'url': f'/users/{upn}/messages/{x}?$select={MAIL_BODY_SELECT}'}
                                                 for k, x in enumerate(chunk)]})
            r.raise_for_status()
            again, wait = [], 1.0
            for resp in r.json().get('responses') or []:
                body, status = resp.get('body'), resp.get('status')
                if status == 200 and isinstance(body, dict) and body.get('id'): out.append(body); continue
                # ...a request Graph THROTTLED inside the batch (429 - a mailbox takes only a few at once) or failed on its side is asked
                # again: kept as its listing's preview, the mail's 255 characters stood for its whole body for good
                if status == 429 or (isinstance(status, int) and status >= 500):
                    try: again.append(chunk[int(resp.get('id'))])
                    except (TypeError, ValueError, IndexError): continue
                    try: wait = max(wait, float(((resp.get('headers') or {}).get('Retry-After')) or 1))
                    except (TypeError, ValueError): pass
                else: logger.debug(f"mail body {resp.get('id')} came back {status}")
            if not again: break
            tries += 1
            if tries > BODY_RETRIES:
                raise RuntimeError(f'Outlook is throttling this mailbox - {len(again)} mail bodies were not given; the folder is read again '
                                   'on the next poll')
            time.sleep(min(wait, 10))
            chunk = again
    return out


def _hydrate(tok: str, upn: str, drop=None):
    """Fill a listed page back in - only what is actually MISSING, like chains completes a thread.
    `drop(m)` names the mail a policy throws away on its envelope alone: that mail keeps the
    255-char preview as its body and costs no request at all."""
    def go(batch):
        want = [m['id'] for m in batch if 'body' not in m and not (drop and drop(m))]
        if not want: return batch
        got = {b['id']: b for b in _mail_bodies(tok, upn, want)}
        return [{**m, **got.get(m['id'], {})} for m in batch]
    return go


def _envelope(m: dict) -> dict:
    """What a bodyless policy rule reads: who sent it, what it is called, and the preview Graph
    hands out free with the listing (a keyword found there is found in the full body too)."""
    frm = (m.get('from') or {}).get('emailAddress') or {}
    return {'from_email': frm.get('address'), 'subject': m.get('subject'), 'body': m.get('bodyPreview')}


_MAIL_MSGS_IMPLEMENTATION = _mail_msgs


def _mail_config(s: dict) -> dict:
    try: cfg = json.loads(s.get('ConfigJson') or '{}')
    except ValueError: return {}
    return cfg if isinstance(cfg, dict) else {}


def _mail_identity(s: dict) -> dict:
    cfg = _mail_config(s)
    return {key: s.get(key) for key in ('LastPolledAt', 'Address', 'ConnectorId', 'Active', 'Channel')} | {
        'folders': cfg.get('folders')}


def _mail_cutoff() -> str:
    return _utc(datetime.now().astimezone())


class _MailSourceChanged(RuntimeError):
    pass


def _mail_progress(s: dict, requested_since: str = None) -> tuple[dict, dict]:
    """Bound continuation state, or empty state when an owner/source edit made it stale."""
    cfg = _mail_config(s)
    cursor = cfg.get('mail_cursor') or {}
    basis = cfg.get('mail_cursor_basis') or {}
    try:
        saved_since = datetime.fromisoformat(str(basis.get('since') or '').replace('Z', '+00:00'))
        wanted_since = datetime.fromisoformat(str(requested_since or basis.get('since') or '').replace('Z', '+00:00'))
        saved_through = datetime.fromisoformat(str(basis.get('through') or '').replace('Z', '+00:00'))
        covers_requested_floor = saved_since <= wanted_since and saved_since <= saved_through
    except (TypeError, ValueError):
        covers_requested_floor = False
    valid = (isinstance(cursor, dict)
             and all(isinstance(k, str) and isinstance(v, str) for k, v in cursor.items())
             and isinstance(basis, dict)
             and all(basis.get(key) == value for key, value in _mail_identity(s).items())
             and covers_requested_floor
             and isinstance(basis.get('through'), str) and bool(basis['through']))
    if not valid: return {}, {}
    return dict(cursor), dict(basis)


def _mail_folder(tok, s: dict, folder: str, since_iso: str, through: str,
                 cursor: dict, handle, save, hydrate=None) -> int:
    """Drain one folder oldest-first, batch by batch, until a short batch says it is exhausted.

    handle(m) takes each message not yet seen this poll and returns what it added. Between
    batches the folder's half-way point is kept in cursor[folder] (and saved through `save`),
    so a fetch that dies resumes from there instead of re-downloading - and the source's
    watermark, which the caller moves only when every folder finished, never steps over mail
    nobody fetched. Within a run, batches follow Graph's opaque continuation URL. After a failed
    run, the saved timestamp is replayed inclusively; no returned-row count is treated as Graph's
    provider cursor."""
    since = cursor.get(folder) or since_iso
    inclusive = folder in cursor
    continuation, used_continuations, seen, n = None, set(), set(), 0
    while True:
        if continuation:
            if continuation in used_continuations:
                raise RuntimeError(f'Graph repeated mail continuation for {folder}')
            used_continuations.add(continuation)
        try:
            result = _mail_msgs(
                tok, s['Address'], since, folder=folder, cap=MAIL_BATCH, through=through,
                **({'inclusive': True} if inclusive else {}), continuation=continuation,
                with_continuation=True)
        except TypeError as exc:
            # Keep the small historical fake-store protocol used by embedders/tests. The real
            # implementation above accepts the frozen bounds and opaque continuation contract.
            if _mail_msgs is _MAIL_MSGS_IMPLEMENTATION or 'unexpected keyword argument' not in str(exc):
                raise
            result = (_mail_msgs(tok, s['Address'], since, folder=folder), None)
        batch, continuation = result if isinstance(result, tuple) else (result, None)
        fresh = [m for m in batch if m['id'] not in seen]
        # the page's bodies, fetched once for the whole batch - never one request per message
        if hydrate and fresh: fresh = hydrate(fresh)
        for m in fresh:
            seen.add(m['id']); n += handle(m)
        if not continuation: break
        if not batch:
            raise RuntimeError(f'Graph mail continuation made no progress for {folder}')
        # This is a safe replay boundary, not a reconstructed Graph cursor. The current run
        # follows `continuation`; a retry asks inclusively from this timestamp and dedupes.
        since, inclusive = batch[-1]['receivedDateTime'], True
        cursor[folder] = since
        save()
    cursor.pop(folder, None); save()
    return n


# where the owner actually typed it - the timeline entry says so, because "you replied" with no
# place is the one thing the owner cannot check against their own memory
SENT_FROM = {'email': 'from your mailbox', 'teams': 'in Teams', 'slack': 'in Slack',
             'whatsapp': 'in WhatsApp', 'telegram': 'in Telegram', 'imessage': 'in Messages'}


def _same_words(a: str, b: str, n: int = 160) -> bool:
    """Two renderings of the SAME reply. The copy that comes back from the Sent folder went out
    through the provider's HTML and back through our stripper, so it is never byte-identical to
    the text approved here - the opening words are what survive both, and the quoted thread the
    provider appends is what makes a prefix the only honest comparison. ...and both are read down to
    their own words first (triage.split_own: cut at the quote head), each the same way: a reply
    shorter than `n` came back with the quoted thread under it and never matched its own copy."""
    x = own_words(a, n)
    return bool(x) and x == own_words(b, n)


def own_words(t: str, n: int = 160) -> str:
    "The opening words a reply is matched by (_same_words): its own words, the quote cut off, spaced and cased alike."
    from .triage import split_own
    return re.sub(r'\s+', ' ', split_own(t or '', floor=1)[0]).strip().lower()[:n]


# ...A NEW EMAIL HAS NO THREAD UNTIL IT GOES (the Codex walk, 2026-11-22): the agent's draft to Gail, "Harbor signage budget", had no conversation,
# and his own mail to Gail with that subject, sent from his mailbox, started one of its own - it joined no task, the draft stood "ready to send",
# and Gail's reply on his thread was filed on an older task. The same letter is a fact of the two: the same subject (a Re:/Fwd: aside) to
# someone it reached
_PREFIX = re.compile(r'^\s*((re|fwd?|aw|wg)\s*:\s*)+', re.I)
def _subject(x) -> str: return ' '.join(_PREFIX.sub('', str(x or '')).split()).lower()
def same_letter(store, rv: dict, sent: dict) -> bool:
    "Is pending email draft `rv` the letter his own sent mail `sent` is - its subject, to someone the draft is to?"
    try: d = json.loads(rv.get('Deliver') or '{}') or {}
    except (TypeError, ValueError): return False
    from .context import _recipients
    to, went = {str(a).lower() for a in (d.get('to') or []) + (d.get('cc') or [])}, {a.lower() for a in _recipients(sent)}
    return d.get('channel') == 'email' and bool(_subject(d.get('subject'))) and _subject(d.get('subject')) == _subject(sent.get('Subject')) and bool(to & went)
def drafted_letter(store, sent: dict):
    "The task whose pending email draft his own sent mail `sent` is (same_letter) - the newest such draft's, else None."
    rv = next((r for r in reversed(store.list_reviews('pending')) if r.get('Kind') != 'action' and not r.get('ConversationId') and same_letter(store, r, sent)), None)
    return rv.get('TaskId') if rv else None


def answered_drafts(store, tid, sent: dict) -> list:
    """Task `tid`'s pending replies on the conversation the owner's own line `sent` is on, drafted before it: what that line may have answered.
    ...and, where his line keeps whom it went to, only a reply to someone it reached: a forward to Gail keeps Erin's conversation and is no
    answer to Erin (her draft stays the agent's to re-plan, as every input it hears)."""
    from .context import _recipients
    from .continuity import addressees
    conv, at = sent.get('ConversationId'), sent.get('SentAt')
    if not conv or not at: return []
    went = {a.lower() for a in _recipients(sent)}
    reached = lambda rv: not went or not (to := addressees(store, rv)) or bool(to & went)
    return [rv for rv in store.list_reviews('pending') if rv.get('TaskId') == tid and rv.get('Kind') != 'action'
            and (rv.get('ConversationId') == conv or (not rv.get('ConversationId') and same_letter(store, rv, sent)))
            and (not rv.get('SentAt') or rv['SentAt'] <= at) and reached(rv)]


# THE OWNER'S LINE ON A CHAT IS THE AGENT'S TO RE-PLAN (the owner, 2026-11-09: "if we respond show on left side and then agent reevaluates if
# action still required"). A second model read each waiting draft against the line and retired or cut it in the agent's name, and re-read a
# working turn's closing words the same way - the agent itself heard the line only when something else woke it. Now a line on a chat where
# the agent's draft waits, or while it works, wakes it to re-plan (ingest.thread_moved, own): it keeps, rewrites or withdraws its own card. A
# line with neither stays context, heard on the next turn (events.py - the owner, 2026-11-08). Where no agent may take the line (a task no
# assistant works, his switch, no AI) the draft stands as it was, his to press or dismiss: no second model reads, cuts or retires it
def owner_line(store, tid, msg: dict, mid, sent: dict) -> None:
    from . import ingest
    if ingest.is_ack(store, sent): return
    worded = [rv for rv in answered_drafts(store, tid, sent) if str(rv.get('DraftText') or '').strip()]
    if not worded and not ingest.live_agent(store, tid): return
    ingest.thread_moved(store, tid, msg, mid, None, 'router', own=True)


def retire_draft_answered_elsewhere(store, tid: int | None, sent: dict) -> list:
    """Resolve reply drafts made obsolete by a reply the owner sent in the native app.

    A provider sync can land well after triage wrote its draft.  The draft belongs to the
    inbound message it was written against, so an owner line later on that same conversation
    is the missing verdict: the reply already went out.  Action approvals are deliberately
    excluded -- sending a chat line cannot approve an unrelated proposed action. On a chat a
    worded draft is left to the task's agent (owner_line) - a taskless one stands as it was, his to press.
    """
    # Taskuary's own "On it - I'll get back to you here." promises the answer; it is not one. Filed as the
    # owner's line (or echoed back as one on Teams), it retired the very draft it promised (2026-09-24, TQ-0731)
    from .ingest import is_ack
    if is_ack(store, sent): return []
    stale = answered_drafts(store, tid, sent)
    if not stale:
        return []
    # ...A CHAT LINE IS ONE LINE, NOT THE REPLY (the owner, 2026-11-09): "voice to text is fixed in 18" from the phone retired a draft that
    # answered six points, five of which never went out. On a chat a worded draft is the task's agent's to re-plan (owner_line); email keeps
    # the retire below - a mail sent from the mailbox is the whole answer. A draft with no words yet (its writer still at work when the
    # owner answered) has nothing to re-plan: the owner's line is the reply it was going to be, retired as before
    from .ingest import CHAT_CHANNELS
    if str(sent.get('Channel') or '').lower() in CHAT_CHANNELS:
        worded = [rv for rv in stale if str(rv.get('DraftText') or '').strip()]
        stale = [rv for rv in stale if rv not in worded]
        if not stale: return []

    # ...SET ASIDE BY THE ONE RULE A CARD THE CHAT MOVED PAST IS (proposals.passed): under a note of its own no surface read it as passed, so
    # the chat had no words to draw greyed and the card went from it. Now it stays where it stood, greyed, and says why (passed_why: "Not
    # sent - you answered Erin yourself") - on the chat, the task page and a press alike
    from . import verdicts
    from .proposals import SET_ASIDE, aside
    for rv in stale:
        verdicts.settle(store, rv['ReviewId'], 'superseded', None, 'you', SET_ASIDE, why=aside(store, rv, time.time(), {**sent, 'Own': True}))

    # Treat this exactly like a successful send through Review - which closes nothing (the owner, 2026-10-18: "sending and
    # closing are two steps"): the task stays open for Mark done.
    if tid:
        from . import verdicts
        verdicts._settle_task_after_sent_reply(store, stale[0], 'you', True)

    # ...AND THE GREYED CARD SAYS IT (passed_why: "Not sent - you answered Erin yourself"), its agent hearing his mail (thread_moved): a line
    # of Taskuary's own under his mail said it a third time (walk 28, J5)
    from . import funnel
    funnel.invalidate()
    # The review transition already wakes the UI, but this final wake happens after the durable
    # Assistant line was written, avoiding a race where an open chat fetched one write too early.
    store._poke('feed-changed', 'task-changed', task_id=tid)
    return stale


def _quotes(q: str, body: str) -> bool:
    "A quote is the quoted message's text, maybe cut short, and a stored body may carry more (a transcript's header): one starts the other."
    x, y = (re.sub(r'\s+', ' ', t or '').strip().lower() for t in (q, body))
    return bool(x and y) and (y.startswith(x[:160]) or x.startswith(y[:160]) or x[:160] in y)


def _answered_task(store, msg: dict, open_ids: set) -> tuple:
    """Which of a room's open tasks the owner's line answers -> (task id or None, decided). The task of the message it quotes, where it
    quotes one (a fact the platform gives); else triage's reader - the road every line in a room takes (ingest.judge) - reads his words
    among the room's lines and tasks, and names the open task they answer, or none (decided, None). With no brain to read it, or a read
    that failed, the task of the newest line said to him before it - undecided where there is none, so the caller's old pick stands."""
    conv, sent_at, quoted = msg.get('conversation_id'), msg.get('sent_at'), msg.get('quoted')
    heard = [m for m in store.thread_messages(conv) if m.get('TaskId') in open_ids and m.get('Direction') != 'out'
             and m.get('Status') not in ('context', 'history', 'skipped')]
    if quoted and (hit := next((m for m in reversed(heard) if _quotes(quoted, m.get('BodyText'))), None)): return hit['TaskId'], True
    from . import ingest
    from .llm import build_llm
    try: llm = build_llm(store, job='triage')
    except Exception: llm = None
    if llm is not None:
        try: v, fail = ingest.judge(store, {**msg, 'from_name': msg.get('from_name') or 'You'}, llm)
        except Exception as e: v, fail = {}, {'err': str(e)[:200]}
        if v and not fail and not v.get('degraded'):
            if v.get('relationship') not in ('continues', 'answers'): return None, True
            named = [v.get('existing_task_id')] + [(store.get_message(i) or {}).get('TaskId') for i in v.get('related_message_ids') or []]
            return next((t for t in named if t in open_ids), None), True
    before = [m for m in heard if not sent_at or (m.get('SentAt') or '') <= sent_at]
    return (before[-1]['TaskId'] if before else None), bool(before)


# THE APP'S OWN SEND IS ON ITS TASK FROM THE MOMENT IT GOES (walk 14): a NEW email a card sent waited for its sent-folder copy to say whom
# it went to, and that copy found no task (it answers no mail, and its thread was new) - so the person he had just written to was a
# stranger, and her answer was filed "nothing to do" beside the task that asked. The send writes its own row: the task, the people, the
# Message-ID and thread where the provider gave them; the sent-folder copy, when it comes, is that row (bind_sent), never a second one
SENT = 'sent:'
BY_CARD = 'review'               # the key in a recorded send's MailMetaJson: the card whose send it is
def record_sent(store, rv: dict, body: str, sent: dict, msg: dict = None, env: dict = None) -> int | None:
    """The outgoing row of email card `rv`, written as it is confirmed sent (verdicts._deliver_review): its MessageId, or None for no email.
    `env`: the envelope the send went with, else the card's own."""
    if str((sent or {}).get('channel') or '').lower() != 'email': return None
    msg, tid = msg or {}, rv.get('TaskId')
    if env is None:
        try: env = json.loads(rv.get('Deliver') or '{}') or {}
        except (TypeError, ValueError): env = {}
    from . import outbound
    subj = ' '.join(str(env.get('subject') or '').split()) or (outbound.re_subject(msg.get('Subject')) if msg else '')
    mid_, refs = sent.get('message_id'), [r for r in sent.get('refs') or [] if r]
    to, cc = [a for a in sent.get('to') or [] if a], [a for a in sent.get('cc') or [] if a]
    # ...the mailbox it left from, always (walk 15: a new email's receipt named none, so its row had none, wrote_to_locally - scoped by mailbox -
    # never saw it, and the person written to 30 s earlier was held as one "you have never written to"): the receipt's, the envelope's, the
    # answered mail's, else where the send itself leaves from (outbound.leaves_from)
    box = sent.get('mailbox') or env.get('mailbox') or msg.get('SourceName') or outbound.leaves_from(store, rv)
    # its thread: the answered mail's, else (SMTP) its own Message-ID - the key an answer to it files under (imapmail.thread_key)
    conv = msg.get('ConversationId') or (refs[0] if refs else mid_)
    # ...and marked the card's own send (by_card), whatever the card's kind: the card draws it, so no surface draws or tells it again - kept
    # when its sent-folder copy binds to it (bind_sent merges the copy's ids into this)
    meta = {BY_CARD: rv['ReviewId'], **({'mid': mid_} if mid_ else {}), **({'refs': refs} if refs else {})}
    mid = store.add_message({'TaskId': tid, 'ExternalId': f"{SENT}{rv['ReviewId']}", 'ConversationId': conv, 'Channel': 'email', 'SourceName': box,
                             'Subject': subj or None, 'FromName': 'You', 'FromEmail': box, 'SentAt': datetime.now().isoformat(timespec='seconds'),
                             'BodyText': body, 'OwnText': body, 'RecipientsJson': json.dumps({'to': to, 'cc': cc}), 'Status': 'context',
                             'Direction': 'out', 'MailMetaJson': json.dumps(meta)})
    if tid: store.add_route(mid, tid, 'attach', None, "sent from this task on the owner's press", [], 'router')
    return mid


def _meta(r) -> dict:
    try: return json.loads((r or {}).get('MailMetaJson') or '{}') or {}
    except (TypeError, ValueError): return {}
def by_card(r) -> bool:
    "Is message row `r` a card's own send (record_sent) - bound to its sent-folder copy or not yet?"
    return bool(_meta(r).get(BY_CARD))
def bind_sent(store, msg: dict) -> bool:
    """Is own mail `msg` the sent-folder copy of a send the app recorded (record_sent)? Then that row takes the copy's ids - its thread,
    Message-ID and link - and no second row is stored. By its Message-ID, else its subject and opening words to the same people."""
    if str(msg.get('channel') or '').lower() != 'email': return False
    from .context import _recipients
    meta, body = msg.get('mail_meta') or {}, msg.get('body') or ''
    went = {str(a).lower() for a in [*(msg.get('to') or []), *(msg.get('cc') or [])]}
    rows = store._rows(f"SELECT * FROM message WHERE ExternalId LIKE '{SENT}%' AND Channel='email' "
                       'AND (SourceName IS NULL OR LOWER(SourceName)=LOWER(?)) ORDER BY MessageId DESC LIMIT 50', (str(msg.get('source_name') or ''),))
    hit = next((r for r in rows if meta.get('mid') and _meta(r).get('mid') == meta['mid']), None) or next(
        (r for r in rows if not _meta(r).get('mid') and _subject(r.get('Subject')) == _subject(msg.get('subject'))
         and _same_words(body, r.get('BodyText') or '') and (not went or went & {a.lower() for a in _recipients(r)})), None)
    if not hit: return False
    both = {**_meta(hit), **{k: v for k, v in meta.items() if v}}
    store._exec('UPDATE message SET ExternalId=?, ConversationId=COALESCE(?, ConversationId), MailMetaJson=?, SourceLink=COALESCE(?, SourceLink) '
                'WHERE MessageId=?', (msg['external_id'], msg.get('conversation_id'), json.dumps(both) if both else None, msg.get('source_link'), hit['MessageId']))
    return True


def ingest_own_message(store, msg: dict, why: str, keep_unmatched: bool = True) -> int:
    """Anything YOU sent - a mail reply, a line in a chat - never gets its own timeline row and
    never becomes work: it rides INSIDE the thread as a 'context' message, which is what the
    Timeline reads to say "you answered this yourself" (store.ANSWERED_AT, timelineState).

    It is kept whether or not a task claims it, and that is the fix for the commonest ending
    there is: you answer a mail in Outlook that Taskuary filed, or one whose task closed
    yesterday. The router only ever matched OPEN tasks, so both of those replies were dropped on
    the floor - the row kept saying nothing had happened, forever (owner, 2026-09-02)."""
    if store.message_exists(msg['external_id']) or bind_sent(store, msg): return 0
    from . import agentchannels
    if agentchannels.swallows(store, msg): return 0          # a chat bound to an agent: the owner's line there was the agent's (heard)
    # ...HIS LINE WAITS FOR WHAT IT ANSWERS TO HAVE A TASK (the owner, 2026-12-28): hours of a chat read back at once, hers were still with triage
    # while his were filed on the spot - on the chat's last task, closed that noon. It is kept now and filed as she is (file_waiting)
    if keep_unmatched and _unjudged(store, msg):
        store.add_message(_own_row(msg, None, {WAITS: {'why': why, 'quoted': msg.get('quoted')}})); return 1
    return _file_own(store, msg, why, keep_unmatched)


WAITS = 'own_waits'               # the key in his line's MailMetaJson while an earlier line of its chat is with triage
def _unjudged(store, msg: dict) -> bool:
    "Is a line said to him before chat line `msg` still with triage?"
    from .ingest import is_chat
    return bool(is_chat(msg) and (c := msg.get('conversation_id')) and store._one(
        "SELECT 1 x FROM message WHERE ConversationId=? AND Status='triaging' AND IFNULL(SentAt,'')<=?", (c, msg.get('sent_at') or '9')))


def file_waiting(store, conv: str):
    "His lines of chat `conv` that waited on triage, each filed once no line before it is with triage (ingest.drain, after each it judged)."
    for r in store._rows("SELECT * FROM message WHERE ConversationId=? AND Status='context' AND TaskId IS NULL AND MailMetaJson LIKE ? ORDER BY SentAt, MessageId",
                         (conv, f'%"{WAITS}"%')) if conv else ():
        meta = _meta(r); w = meta.pop(WAITS, None) or {}
        msg = {'external_id': r['ExternalId'], 'channel': r['Channel'], 'conversation_id': conv, 'source_name': r['SourceName'], 'subject': r['Subject'],
               'from_email': r['FromEmail'], 'sent_at': r['SentAt'], 'body': r['BodyText'], 'own_text': r['OwnText'], 'source_link': r['SourceLink'],
               'quoted': w.get('quoted'), 'mail_meta': meta}
        if _unjudged(store, msg): continue
        store._exec('UPDATE message SET MailMetaJson=? WHERE MessageId=?', (json.dumps(meta) if meta else None, r['MessageId']))
        _file_own(store, msg, w.get('why') or '', mid=r['MessageId'])


def _own_row(msg: dict, tid, meta: dict = None) -> dict:
    meta = {**(msg.get('mail_meta') or {}), **(meta or {})}
    return {'TaskId': tid, 'ExternalId': msg['external_id'], 'ConversationId': msg.get('conversation_id'),
            'Channel': msg['channel'], 'SourceName': msg.get('source_name'),
            'Subject': msg.get('subject'), 'FromName': 'You', 'FromEmail': msg.get('from_email'),
            'SentAt': msg.get('sent_at'), 'BodyText': msg.get('body'),
            'OwnText': msg.get('own_text') or None,
            # ...and whom it went to, as an arrival keeps them (ingest): a forward to Gail on Erin's thread is no answer to Erin
            **({'RecipientsJson': json.dumps({'to': list(msg.get('to') or []), 'cc': list(msg.get('cc') or [])})}
               if msg.get('to') or msg.get('cc') else {}),
            'SourceLink': msg.get('source_link'), 'Status': 'context', 'Direction': 'out',   # yours: outgoing (X1)
            'MailMetaJson': json.dumps(meta) if meta else None}


def _file_own(store, msg: dict, why: str, keep_unmatched: bool = True, mid: int = None) -> int:
    "His own line on the task it answers, that task told of it. `mid`: the row it already has (file_waiting)."
    conv, body = msg.get('conversation_id'), (msg.get('body') or '').strip()
    on = [s['task_id'] for s in store.snapshots() if conv and conv in s['conversation_ids']]
    # TASKUARY READING BACK ITS OWN SEND is filed on the task whose card sent it, by the card's own record (walk 12, 2026-11-23): filed by
    # thread, TQ-0001's reply landed on TQ-0002 beside it - "You answered Erin Blake yourself" over TQ-0002's live draft, its agent woken
    ours = next((rv for rv in store.sent_replies(conversation_id=conv) if _same_words(body, rv.get('FinalText') or rv.get('DraftText') or '')), None) if conv else None
    # ...then by WHAT IT ANSWERS, the one lookup an arrival takes (ingest.identity_route): his reply to the first mail is the first task's
    # TWO OPEN TASKS IN ONE ROOM: the first snapshot was arbitrary, and a group's answer to a new voice note was filed on the
    # older ask beside it. The owner answers what their line quotes, when it quotes one - else what triage reads his words to answer.
    from .ingest import answers
    # ...and in a room with several open tasks, the one his words answer, as triage reads them - or none (_answered_task)
    tid, read = (ours or {}).get('TaskId') or store.task_of_parent(conv, answers(msg)), False
    if not tid and len(set(on)) > 1: tid, read = _answered_task(store, msg, set(on))
    if not tid and not read:
        tid = ((on[0] if on else None) or store.task_for_conversation(conv, msg.get('subject'))
               or drafted_letter(store, {'Subject': msg.get('subject'), 'RecipientsJson': json.dumps({'to': list(msg.get('to') or []), 'cc': list(msg.get('cc') or [])})}))
    if not tid and not keep_unmatched: return 0
    if mid is None: mid = store.add_message(_own_row(msg, tid))
    elif tid: store.arrive(mid, tid)
    sent = store.get_message(mid) or {}
    if not ours: retire_draft_answered_elsewhere(store, tid, sent)
    if not tid: return 1
    store.add_route(mid, tid, 'attach', None, why, [], 'router')
    # ...unless Taskuary is reading back its OWN send. That reply already has its line on the
    # timeline ("Sent by email to ..."), and a second entry under it saying "You replied" read as
    # the owner having answered twice.
    if not ours:
        store.add_comment(tid, 'you', 'human',
                          f"You replied {SENT_FROM.get(msg['channel'], 'outside Taskuary')}: {body[:300]}")
        # ...and the task's assistant hears that you already answered, wherever you did (Task 4.5): what is left is its to re-plan.
        # Never Taskuary's own acknowledgement, which promises an answer and is not one
        from . import ingest
        # ...HIS ANSWER GIVEN OUTSIDE IS HIM SPEAKING (walk 15, S7): it answers the question the task's agent asked him by the road his typed line
        # takes (workerstate.line_answers) - heard before the agent wakes on it; its choices grey, and the header, rail and phone read that state
        if not ingest.is_ack(store, sent):
            from . import workerstate
            workerstate.line_answers(store, tid, body, 'owner')
        # ...but A LINE THE OWNER SAID IN A CHAT is context, never a turn (the owner, 2026-11-08: "it should show what i sent ... even if it
        # does not trigger as a prompt"): it stands in the task's chat as theirs, and the agent hears it on its next turn (events.py)
        # - at once where its draft waits or it is at work (owner_line)
        if ingest.is_chat(msg): owner_line(store, tid, msg, mid, sent); return 1
        if not ingest.is_ack(store, sent):
            went = ingest.thread_moved(store, tid, msg, mid, None, 'router', own=True)
            # ...and a reply his mail did not answer (it went to others - answered_drafts) where no agent heard it: the arrival writer's draft
            # on a task no agent worked stood greyed under his newer mail with nothing at work. It is owed still, the agent's to write as an
            # arrival's is (reply_to_agent) - it reads the thread, his mail with it
            left = [rv for rv in store.list_reviews('pending') if rv.get('TaskId') == tid and rv.get('Kind') in ('draft', 'draft_reply')
                    and rv.get('ConversationId') == conv]
            if not went and left: ingest._spawn(ingest.reply_to_agent, store, tid)
            # ...and every OTHER open task on the thread hears it too (the stress run, 2026-11-05): a follow-up that was a new ask made a
            # second task on one thread, the owner's answer was filed on the newer one, and the first's agent never heard that he had answered
            for other in sorted(set(on) - {tid}):
                if (store.get_task(other) or {}).get('Status') not in ('done', 'dropped'):
                    ingest.thread_moved(store, other, msg, mid, None, 'router', own=True)
    return 1


def ingest_outbound_mail(store, mailbox: str, m: dict) -> int:
    return ingest_own_message(store, {
        'external_id': f"graph:{m['id']}", 'channel': 'email', 'source_name': mailbox,
        'subject': m.get('subject'), 'from_email': mailbox, 'body': _body(m), 'own_text': _own(m),
        'to': _addrs(m.get('toRecipients')), 'cc': _addrs(m.get('ccRecipients')), 'conversation_id': m.get('conversationId'), 'source_link': m.get('webLink'),
        'sent_at': _local(m.get('receivedDateTime') or m.get('sentDateTime') or ''),
        'mail_meta': {'folder': 'sentitems', 'focus': m.get('inferenceClassification'),
                      'flag': (m.get('flag') or {}).get('flagStatus'), 'invite': is_invite(m), **_mail_ids(m)}},
        'your reply on this thread - kept for context')


# ── Teams chats ─────────────────────────────────────────────────────────────────────
# Three roads out of Graph, and only one works:
#   /chats/{id}/messages   - refuses (403) every chat HOSTED IN ANOTHER ORG'S TENANT, which
#                            is exactly where the external-vendor threads live;
#   /chats/getAllMessages  - rejects every lastModifiedDateTime filter we can form and pages
#                            OLDEST first, so it hands back years of bot attachment posts;
#   .../getAllMessages/delta - takes the filter, pages NEWEST first, and includes those
#                            externally-hosted chats. That is the one.
def _utc(dt) -> str:
    from datetime import timezone
    return dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')


# A LATE MESSAGE IS NOT A LOST ONE (the owner, 2026-11-13: "a bad bug dropping messages silently"). getAllMessages reads Microsoft's
# export copy of the chats, and that copy lags the chat itself - by over half an hour on a bad morning. A filtered window ("modified
# after the last poll, less five minutes") then asked once for each stretch of time: a message that landed in the export after its
# stretch had been asked for carried an older lastModifiedDateTime than the next window, and was never asked for again. So the window
# is only the FIRST read: it hands back Graph's own delta link, kept on the source (`state['link']`), and every poll after follows it -
# everything that landed since, however late and whatever its timestamp. A link Graph no longer honours (410 Gone, or a 400/404 for a
# token it dropped) starts over from the window. A read cut short at `cap` keeps its nextLink, so the next poll goes on from there.
def _teams_delta(tok, upn, since_iso, cap=200, state=None):
    """Every chat message this user can see, newest first on a first read: since a timestamp, or since the last read when `state`
    carries the delta link that read handed back. `state` is the source's own (ingest_teams_chats): the link is updated in it."""
    start, window = f'{GRAPH}/users/{upn}/chats/getAllMessages/delta', {'$top': 50, '$filter': f'lastModifiedDateTime gt {since_iso}'}
    link = (state or {}).get('link')
    (url, params), out = (link, None) if link else (start, window), []
    while url and len(out) < cap:
        r = requests.get(url, headers={'Authorization': f'Bearer {tok}'}, params=params, timeout=45)
        if link and r.status_code in (400, 404, 410):
            logger.info(f'teams {upn}: the delta link is no longer honoured ({r.status_code}) - reading the window again')
            link, url, params, out, state['link'] = None, start, window, [], None; continue
        if r.status_code == 403:
            raise RuntimeError('token OK but chat read DENIED (403) - app-only Chat.Read.All is a Microsoft '
                               'protected API: submit the approval form for this app registration')
        r.raise_for_status()
        j = r.json()
        out += j.get('value', [])
        url, params = j.get('@odata.nextLink'), None       # the nextLink carries the filter itself
        if state is not None: state['link'] = url or j.get('@odata.deltaLink') or state.get('link')
    return out if state is not None else out[:cap]          # a kept link is past every message read: none may be cut


def _teams_user_delta(tok, since_iso, cap=200, state=None):
    """The same feed for a person's own sign-in (a Teams card's MsSignIn): getAllMessages is app-only, so their chats
    one by one - the ones whose last message is past the watermark (Graph lists /me/chats newest first), each read since
    it. Newest first, like the delta, and each message carries its chatId as the delta's do.
    ...and each chat since ITS OWN newest message already in (`state['seen']`, ingest_teams_chats), not only since the poll: a message
    that shows up after its poll, older than the next window, is still newer than the last one taken from its chat."""
    h, chats, out, seen = {'Authorization': f'Bearer {tok}'}, [], [], (state or {}).get('seen') or {}
    lo = lambda ch: min(seen[ch['id']], since_iso) if seen.get(ch['id']) else since_iso
    url = f'{GRAPH}/me/chats'
    params = {'$top': 50, '$expand': 'lastMessagePreview', '$orderby': 'lastMessagePreview/createdDateTime desc'}
    when = lambda x: str((x.get('lastMessagePreview') or {}).get('createdDateTime') or x.get('lastUpdatedDateTime') or '')
    while url and len(chats) < 200:
        r = requests.get(url, headers=h, params=params, timeout=45)
        if r.status_code == 403:
            raise RuntimeError('signed in, but chat read DENIED (403) - sign in again on the Teams card and accept the chat permissions')
        r.raise_for_status()
        j = r.json(); page = j.get('value', [])
        chats += [x for x in page if when(x) > lo(x)]
        url, params = (j.get('@odata.nextLink') if all(when(x) > since_iso for x in page) else None), None   # the rest are older still
    for ch in chats:
        r = requests.get(f'{GRAPH}/chats/{ch["id"]}/messages', headers=h, timeout=45,
                         params={'$top': 50, '$orderby': 'lastModifiedDateTime desc', '$filter': f'lastModifiedDateTime gt {lo(ch)}'})
        if r.status_code in (403, 404):            # one chat refused (a federated thread) must not blind the rest
            logger.warning(f"teams chat {ch['id'][:24]} not readable ({r.status_code})"); continue
        r.raise_for_status()
        out += [{**m, 'chatId': m.get('chatId') or ch['id']} for m in r.json().get('value', [])]
    return sorted(out, key=lambda m: m.get('lastModifiedDateTime') or m.get('createdDateTime') or '', reverse=True)[:cap]


def _chat_meta(tok, chat_id, cache):
    """(topic, kind) for a chat. Readable even for chats whose MESSAGES are refused, so a
    group thread keeps its real name on the timeline."""
    if chat_id in cache: return cache[chat_id]
    meta = ('', 'chat')
    try:
        r = requests.get(f'{GRAPH}/chats/{chat_id}', headers={'Authorization': f'Bearer {tok}'}, timeout=20)
        if r.status_code == 200:
            j = r.json()
            meta = (j.get('topic') or '', j.get('chatType') or 'chat')
    except requests.RequestException as e:
        logger.debug(f'teams chat lookup failed for {chat_id[:24]}: {e}')
    cache[chat_id] = meta
    return meta


def _graph_user(tok, oid, cache):
    """AAD object id -> (name, address). Cached per poll: the sender's address is what memory
    notes, skip-sender rules and the whole triage funnel key on."""
    if oid in cache: return cache[oid]
    who = ('Teams user', '')
    j = _directory_user(tok, oid)
    if j:
        who = (j.get('displayName') or 'Teams user', j.get('mail') or j.get('userPrincipalName') or '')
        # a B2B guest sits in the owner's directory with the owner's tenant id - its own type and #EXT# say it is not staff
        cache[('guest', oid)] = org_member(j) is False
        cache[('user', oid)] = j
    cache[oid] = who
    return who


def _directory_user(tok, who) -> dict:
    """The directory entry for an AAD object id (or a UPN), {} when Graph will not say. userType is not in the basic profile
    User.ReadBasic.All grants, and asking for it there is refused outright (403) - which since 0.3.9.15 cost every Teams sender
    their address too, so a refusal asks again for the basic profile alone."""
    h = {'Authorization': f'Bearer {tok}'}
    try:
        for sel in ('displayName,mail,userPrincipalName,userType', 'displayName,mail,userPrincipalName'):
            r = requests.get(f'{GRAPH}/users/{who}', headers=h, timeout=20, params={'$select': sel})
            if r.status_code == 200: return r.json() or {}
            if r.status_code not in (400, 403): break
    except (requests.RequestException, ValueError) as e:
        logger.debug(f'teams user lookup failed for {who}: {e}')
    return {}


def org_member(j: dict, own_dom: str = ''):
    """Is this directory entry staff of the owner's own organisation? True / False, None when Graph's answer cannot tell. Asked
    through the owner's own token, so the entry IS in the owner's directory: a Member is staff, a Guest (userType, #EXT# in the
    UPN) is not. Without userType (the basic profile), an address on the owner's own Teams domain is staff."""
    if not j: return None
    upn = str(j.get('userPrincipalName') or '').lower()
    if j.get('userType') == 'Guest' or '#ext#' in upn: return False
    if j.get('userType') == 'Member': return True
    d = str(j.get('mail') or upn).rsplit('@', 1)[-1].lower() if '@' in str(j.get('mail') or upn) else ''
    return True if own_dom and d == own_dom.lower() else None


ORG_REASON = 'in your own organisation on Teams'
_ORG, _ORG_RETRY = {}, 600           # (teams account, sender key) -> (verdict, when): a failed lookup is asked again after 10 min

def teams_org(store, account: str, key: str):
    """Re-resolve a Teams sender recorded before the organisation was (Graph refused the lookup, or the line predates
    0.3.9.15): their directory entry through the Teams card's own token. True / False, None when it cannot be told - and the
    caller then keeps the ordinary chat rule. A member is remembered (sender_trust), so the network is asked once per person."""
    key = str(key or '').strip().lower()
    if not key: return None
    if store.trusted_sender('teams', key) == ORG_REASON: return True
    hit = _ORG.get((account, key))
    if hit and (hit[0] is not None or time.time() - hit[1] < _ORG_RETRY): return hit[0]
    verdict = None
    try:
        from .outbound import _graph_token, _source_connector_id
        tok = _graph_token(store, 'teams', _source_connector_id(store, 'teams', account))
        who = key[6:] if key.startswith('teams:') else key if '@' in key else ''
        if who: verdict = org_member(_directory_user(tok, who), str(account or '').rsplit('@', 1)[-1] if '@' in str(account or '') else '')
    except Exception as e: logger.debug(f'teams sender {key} not re-resolved: {e}')
    _ORG[(account, key)] = (verdict, time.time())
    if verdict: store.remember_trust('teams', key, ORG_REASON)
    return verdict


_MEMBER = {}
# ...and on disk: a member list is a directory fact, asked of Teams once per person ever. Held only in this process, every restart asked again
# on the first open of each task a Teams person wrote on - up to 20 s on the open, a page that should be one read of the store (2026-12-12)
def _members_file():
    from . import config
    return config.home() / 'cache' / 'teams_members.json'

def _members_kept() -> dict:
    try: return json.loads(_members_file().read_text(encoding='utf-8'))
    except Exception: return {}

def _members_keep(k: str, v: dict):
    try:
        f = _members_file(); f.parent.mkdir(parents=True, exist_ok=True)
        d = _members_kept(); d[k] = v; f.write_text(json.dumps(d), encoding='utf-8')
    except Exception as e: logger.debug(f'teams: a member answer was not kept - {e}')

def teams_member(store, account: str, conversation_id: str, key: str) -> dict:
    """{'tenant', 'email'} of a Teams sender, read from the chat's member list through the Teams card's token - a directory lookup
    404s for someone outside the owner's organisation, the chat's members still name them (2026-10-22). {} when it cannot be told."""
    key, cid = str(key or '').strip().lower(), str(conversation_id or '')
    uid = key[6:] if key.startswith('teams:') else ''
    if not cid.startswith('teams:') or not (uid or '@' in key): return {}
    if (account, cid, key) in _MEMBER: return _MEMBER[(account, cid, key)]
    if (dk := f'{account}|{cid}|{key}') in (kept := _members_kept()): _MEMBER[(account, cid, key)] = kept[dk]; return kept[dk]
    out, read = {}, False
    try:
        from .outbound import _graph_token, _source_connector_id
        tok = _graph_token(store, 'teams', _source_connector_id(store, 'teams', account))
        r = requests.get(f'{GRAPH}/chats/{cid[6:]}/members', headers={'Authorization': f'Bearer {tok}'}, timeout=20)
        if r.status_code != 200: logger.info(f'teams: the members of a chat could not be read ({r.status_code})')
        read = r.status_code == 200                            # ...only a list Teams gave is kept: a failed read is asked again
        for m in ((r.json() or {}).get('value') or []) if r.status_code == 200 else []:
            if (uid and str(m.get('userId') or '').lower() == uid) or (not uid and str(m.get('email') or '').lower() == key):
                out = {'tenant': str(m.get('tenantId') or '').lower(), 'email': str(m.get('email') or '').lower()}; break
    except Exception as e: logger.info(f"teams: a sender's organisation could not be read - {e}")
    _MEMBER[(account, cid, key)] = out
    if read: _members_keep(dk, out)
    return out


def _token_tenant(tok: str) -> str:
    "The directory a Graph access token was issued in (its tid claim), '' when it is not a readable JWT. Read, never trusted for auth."
    try:
        part = str(tok or '').split('.')[1]
        return str(json.loads(base64.urlsafe_b64decode(part + '=' * (-len(part) % 4))).get('tid') or '').lower()
    except (IndexError, ValueError, TypeError, AttributeError): return ''


def teams_internal(user: dict, tenant: str, guest: bool = False) -> bool:
    """Is this Teams sender a member of the owner's own organisation? Graph's from.user carries the sender's tenant; the owner's
    "Teams should be always safe since it's internal" (2026-10-21) meant colleagues - so the connection's own tenant, and not a
    guest, nor a federated or anonymous user from outside it."""
    kind = str(user.get('userIdentityType') or 'aadUser')
    return bool(tenant) and str(user.get('tenantId') or '').lower() == tenant and kind in ('aadUser', 'onPremiseAadUser') and not guest


# A picture in a Teams message is not an attachment. Graph reports attachments: [] and puts
# the image in the BODY as <img src=".../hostedContents/{id}/$value">, which _clean strips
# along with every other tag - so "the screenshot IS the ask" worked for mail and silently
# lost the picture on chat. Same shape as a Graph fileAttachment coming out, so the existing
# pipeline (images_for_triage before the row exists, save_attachments after) is reused whole.
_HOSTED = re.compile(r'<img[^>]+src="([^"]*?/hostedContents/[^"]*?)"', re.I)


def hosted_images(tok: str, html: str, cap: int = 4, where: str = '') -> list:
    out = []
    from urllib.parse import urlparse
    for i, url in enumerate(dict.fromkeys(_HOSTED.findall(html or '')).keys()):
        if i >= cap: break
        # the token goes to Graph and nowhere else: any chat participant can put an <img> with
        # their own host in a message body, and the fetch used to hand them the bearer (audit 2026-09-02)
        if (urlparse(unescape(url)).hostname or '').lower() != 'graph.microsoft.com': continue
        try:
            r = requests.get(unescape(url), headers={'Authorization': f'Bearer {tok}'}, timeout=30)
            r.raise_for_status()
        except Exception as e:
            # one readable line, not the signed hostedContents URL twice over: it is 900
            # characters of query string, it says nothing the status code does not, and two
            # of them per message buried the rest of the sync log. 403 here is the membership
            # check described below - expected, not a fault to hunt.
            code = getattr(getattr(e, 'response', None), 'status_code', None)
            why = ('Microsoft refused it for this chat (403 - the app is not a member)' if code == 403
                   else f'HTTP {code}' if code else str(e)[:120])
            logger.warning(f'teams image {i + 1} not readable{f" in {where}" if where else ""}: {why}')
            continue
        ct = (r.headers.get('Content-Type') or 'image/png').split(';')[0].strip()
        out.append({'id': hashlib.sha1(url.encode()).hexdigest()[:16],
                    'name': f"image-{i + 1}.{(ct.split('/')[-1] or 'png').replace('jpeg', 'jpg')}",
                    'contentType': ct, 'size': len(r.content), 'isInline': True,
                    'contentBytes': base64.b64encode(r.content).decode()})
    return out


# mailbox -> its directory object id. Looked up on every 30 s poll it was ~2,880 identical calls a day;
# keyed by the address, so pointing the card at another mailbox looks that one up, and a failed lookup
# is never kept, so the next poll asks again.
_TEAMS_ME = {}


def slack_msg(src: dict, m: dict, own: str = '', names: dict | None = None) -> dict:
    """One Slack line as ingest takes it. A channel id starting with D is Slack's direct message - the one-to-one mark.
    ...and WHICH WORKSPACE the sender is in (the owner, 2026-10-26: Slack has no domains, so a member of the owner's own workspace
    is known like Teams' own organisation): the line's user_team - a Slack Connect sender's home workspace - else its team.
    `internal` only when the connection's own workspace (`own`, auth.test's team_id) was known, like Teams' own word."""
    team = str(m.get('user_team') or m.get('team') or '')
    name = ' '.join(str((m.get('user_profile') or {}).get('real_name') or '').split())
    meta = {**({'dm': True} if str(src.get('Address') or '').startswith('D') else {}), **({'team': team} if team else {}),
            **({'internal': team == own} if team and own else {}), **({'team_name': names[team]} if team and (names or {}).get(team) else {}),
            **({'name': name} if name else {}),
            # a reply in a thread shown in the channel too (thread_broadcast): its answer goes under the thread's first line, not under it
            **({'thread': str(m['thread_ts'])} if m.get('thread_ts') and str(m['thread_ts']) != str(m.get('ts')) else {})}
    return {'external_id': f"slack:{src['Address']}:{m.get('ts')}", 'channel': 'slack', 'subject': None, 'body': m.get('text'),
            # ...and that first line is the one it answers (ingest.with_parent reads it from the store)
            **({'reply_to': {'ext': f"slack:{src['Address']}:{meta['thread']}"}} if meta.get('thread') else {}),
            'from_name': m.get('user'), 'conversation_id': f"slack:{src['Address']}", 'source_name': src['Address'],
            'sent_at': datetime.fromtimestamp(float(m.get('ts', 0))).strftime('%Y-%m-%d %H:%M:%S'), **({'mail_meta': meta} if meta else {})}


# A PERSON'S LINE in Slack's history: no subtype, or one of these - "also send to the channel" (a thread reply shown in it), a line with a file
# or a picture in it, and /me. Every other subtype is Slack's own (a join, a topic, an edit) or an app's.
SLACK_SAID = frozenset({'thread_broadcast', 'file_share', 'me_message'})
def slack_said(m: dict) -> bool: return not m.get('subtype') or m['subtype'] in SLACK_SAID


def slack_files(tok: str, m: dict, cap: int = 4) -> tuple[list, list]:
    """The files on one Slack line, shaped like a Graph fileAttachment (save_attachments, vision), and the kinds that could not be read
    (messengers.unread_note). Without files:read Slack answers the download with its sign-in PAGE, 200 OK - that is not the picture."""
    from urllib.parse import urlparse
    out, missed = [], []
    for f in (m.get('files') or [])[:cap]:
        kind, ct = ('picture' if str(f.get('mimetype') or '').startswith('image/') else 'file'), str(f.get('mimetype') or 'application/octet-stream')
        url = f.get('url_private_download') or f.get('url_private') or ''
        try:
            if (urlparse(url).hostname or '').lower().rsplit('.', 2)[-2:] != ['slack', 'com']: raise ValueError('not a Slack address')
            if int(f.get('size') or 0) > 25 * 2**20: raise ValueError('over 25 MB')
            r = requests.get(url, headers={'Authorization': f'Bearer {tok}'}, timeout=60)
            r.raise_for_status()
            if 'text/html' in (r.headers.get('Content-Type') or '') and 'html' not in ct: raise ValueError('Slack sent its sign-in page - the app lacks files:read')
        except Exception as e:
            logger.warning(f"slack file {f.get('id')} not readable: {str(e)[:160]}"); missed.append(kind); continue
        out.append({'id': str(f.get('id') or '')[:60], 'name': f.get('name') or f"{kind}.{ct.split('/')[-1]}", 'contentType': ct.split(';')[0],
                    'size': len(r.content), 'contentBytes': base64.b64encode(r.content).decode(), 'isInline': kind == 'picture'})
    return out, missed


def slack_own_team(store, c: dict, tok: str) -> str:
    "The connection's own workspace (auth.test's team_id), asked once and kept on the connector; '' when Slack would not say."
    cfg = _cfg(c)
    if cfg.get('team_id'): return str(cfg['team_id'])
    try: a = _slack(tok, 'auth.test')
    except Exception as e:
        logger.info(f'slack: the workspace of this connection could not be read - {e}'); return ''
    if a.get('team_id'): store.merge_connector_config(c['ConnectorId'], {'team_id': str(a['team_id']), 'team_name': str(a.get('team') or '')})
    return str(a.get('team_id') or '')


_SLACK_TEAMS = {}     # workspace id -> its name; '' when team.info refused (no team:read) - the button then says "their Slack workspace"

def slack_team_name(tok: str, team: str) -> str:
    "A Slack Connect sender's workspace name, for its Trust button: one team.info per workspace per run, never in the way of a poll."
    if team not in _SLACK_TEAMS:
        try: _SLACK_TEAMS[team] = str((_slack(tok, 'team.info', team=team).get('team') or {}).get('name') or '')
        except Exception as e:
            logger.info(f'slack: the name of workspace {team} could not be read - {e}'); _SLACK_TEAMS[team] = ''
    return _SLACK_TEAMS[team]


def teams_quote(tok: str, cid: str, m: dict) -> dict | None:
    """The line a Teams message quotes, for ingest.with_parent: Graph puts a quoted reply in `attachments` as a messageReference - its id the
    quoted message's, its content the sender and a preview - and only a tag in the body, which _clean drops. `fetch` reads it whole by id."""
    a = next((a for a in m.get('attachments') or [] if a.get('contentType') == 'messageReference' and a.get('id')), None)
    if not a or not cid: return None
    try: c = json.loads(a.get('content') or '{}')
    except ValueError: c = {}
    who = next((x.get('displayName') for x in ((c.get('messageSender') or {}).get(k) or {} for k in ('user', 'application')) if x.get('displayName')), '')
    def fetch():
        r = requests.get(f"{GRAPH}/chats/{cid}/messages/{a['id']}", headers={'Authorization': f'Bearer {tok}'}, timeout=20)
        if r.status_code != 200: logger.info(f'teams: a quoted message could not be read ({r.status_code}) - its preview stands'); return None
        j = r.json()
        return {'who': ((j.get('from') or {}).get('user') or {}).get('displayName'), 'at': _local(j.get('createdDateTime') or ''),
                'text': _clean((j.get('body') or {}).get('content'))}
    return {'ext': f"teams:{cid}:{a['id']}", 'who': who, 'text': _clean(c.get('messagePreview')) or c.get('messagePreview') or '', 'fetch': fetch}


def _teams_text(content):
    """Keep Teams list boundaries in the saved text before removing HTML."""
    content = content or ''
    if not re.search(r'<li\b', content, re.I):
        return _clean(content)
    tags = re.compile(r'''<(/?)(ul|ol|li)\b(?:[^>"']|"[^"]*"|'[^']*')*>\s*''', re.I)
    counts = {}
    # Without a start, a reversed list begins at its direct child count.
    if 'reversed' in content.lower():
        parents = []
        for m in tags.finditer(content):
            if m[2].lower() == 'li':
                if not m[1] and parents: counts[parents[-1]] += 1
            elif m[1]:
                if parents: parents.pop()
            else:
                parents.append(m.start())
                counts[m.start()] = 0

    stack = []
    # Consume quoted values whole so a title cannot supply list attributes.
    attrs = re.compile(r'''(?i)"[^"]*"|'[^']*'|\s(start|value|reversed)(?=[\s=>])''')
    def list_attrs(tag):
        return {m[1].lower(): m.start() for m in attrs.finditer(tag) if m[1]}

    def ordinal(tag, positions, key, default):
        if key not in positions: return default
        value = _attr(tag[positions[key]:], key)
        return int(value) if re.fullmatch(r'[+-]?[0-9]{1,10}', value) else default

    def marker(match):
        closing, tag = match[1], match[2].lower()
        if tag != 'li':
            if closing:
                if stack: stack.pop()
            elif tag == 'ul':
                stack.append(None)
            else:
                positions = list_attrs(match[0])
                reverse = 'reversed' in positions
                start = ordinal(match[0], positions, 'start', counts[match.start()] if reverse else 1)
                stack.append((start, -1 if reverse else 1))
            return '\n'
        if closing: return ''
        if not stack or stack[-1] is None: return '\n- '
        number, step = stack[-1]
        number = ordinal(match[0], list_attrs(match[0]), 'value', number)
        stack[-1] = (number + step, step)
        return f'\n{number}. '
    return _clean(tags.sub(marker, content))


def ingest_teams_chats(store, upn: str, tok: str, since, llm=None, file_only=False, read_it=False, user=False, state=None, feed=None) -> int:
    """Teams as an inbound channel: each chat is a conversation (so a thread keeps building
    ONE task, like a mail thread), each human message an item on the timeline. Bot posts,
    call-started events, deletions and empty bodies are not messages anybody has to act on.
    `state`: the source's read state, updated in place for the caller to keep once this returns - the delta link (_teams_delta),
    `seen` (each chat's newest message the feed handed over, whatever became of it: teams_late and the sign-in road's per-chat
    mark) and `from` (where reading began: nothing older is owed). `feed`: these messages instead of the delta read (teams_late)."""
    since_iso, users, chats, n = _utc(since), {}, {}, 0
    if state is not None: state.setdefault('from', since_iso); seen = state.setdefault('seen', {})
    touched = set()                                # chats to mark read once, not per message
    me = _TEAMS_ME.get(upn.lower(), '')
    if not me:
        try:
            r = requests.get(f'{GRAPH}/users/{upn}', headers={'Authorization': f'Bearer {tok}'},
                             params={'$select': 'id'}, timeout=20)
            me = r.json().get('id', '') if r.status_code == 200 else ''
            if me: _TEAMS_ME[upn.lower()] = me
        except requests.RequestException:
            pass
    if feed is None: feed = _teams_user_delta(tok, since_iso, state=state) if user else _teams_delta(tok, upn, since_iso, state=state)
    as_him = user                    # read as the owner (his own sign-in) or as an app - `user` is each message's sender below
    tenant = _token_tenant(tok)
    # oldest first, so threads read in order - by when each was written: a delta link's pages need not be newest first
    for m in sorted(reversed(feed), key=lambda m: m.get('createdDateTime') or ''):
        if state is not None and m.get('chatId'): seen[m['chatId']] = max(seen.get(m['chatId']) or '', m.get('createdDateTime') or '')
        user = (m.get('from') or {}).get('user') or {}
        source = m.get('body') or {}
        content = source.get('content') or ''
        plain = (source.get('contentType') or '').lower() == 'text'
        raw_html = '' if plain else content
        body = content.strip() if plain else _teams_text(raw_html)
        # Deleted at the source. Teams' delta reports it (mail's plain $top list does not, so
        # the mailbox side of this needs a delta migration before it can say the same). If we
        # already carry the row, say so on it rather than leaving a message on the Timeline that
        # no longer exists in the chat - and never remove it: work may hang off it.
        if m.get('deletedDateTime'):
            cid_d = m.get('chatId') or ''
            if cid_d: store.withdraw_message(f'teams:{cid_d}:{m["id"]}')
            continue
        if m.get('messageType') != 'message' or not user.get('id') or not body: continue
        cid = m.get('chatId') or ''
        # A CHAT BOUND TO AN AGENT (agentchannels.py): its members' lines go to the agent, and nobody's become work
        from . import agentchannels
        if cid and agentchannels.bound(store, 'teams', cid):
            addr_ = _graph_user(tok, user['id'], users)[1]
            def media(raw_=raw_html):
                from .messengers import _files
                got = hosted_images(tok, raw_)
                return _files(got, ['picture'] * (len(set(_HOSTED.findall(raw_))) - len(got)))
            agentchannels.heard(store, 'teams', cid, [user['id'], addr_], body, f'teams:{cid}:{m["id"]}', from_me=user['id'] == me,
                                name=user.get('displayName') or '', media=media)
            continue
        topic, kind = _chat_meta(tok, cid, chats) if cid else ('', 'chat')
        name, addr = _graph_user(tok, user['id'], users)
        name = user.get('displayName') or name
        # fetched BEFORE triage, like the mail path: the classifier has to see the screenshot
        # to judge it, and afterwards is too late
        atts = hosted_images(tok, raw_html, where=topic or f'chat with {name}')
        # a picture we could not FETCH must not vanish silently the way it used to. Graph
        # refuses hostedContents unless the app registration carries ChatMessage.Read.All, and
        # "the screenshot was the whole ask" is exactly the message you cannot afford to read
        # as a sentence with a hole in it, so the row says what is missing.
        #
        # And it is NOT a missing consent, which is what this comment used to claim: the token
        # carries ChatMessage.Read.All and hostedContents still answers 403 AclCheckFailed -
        # a MEMBERSHIP check on the chat, not a scope check. An app-only connection is not in
        # the chat, so no permission grant fixes it; that would take delegated auth.
        missed = len(set(_HOSTED.findall(raw_html))) - len(atts)
        # ...WITH THE WAY PAST (the owner, 2026-11-17: "need this fixed"): read as an app, the card's own Sign in with Microsoft - as him, a
        # member of the chat, the picture is his to read; read as him already, only Teams itself shows it
        if missed > 0:
            body += ('\n\n[' + f"{missed} image{'s' if missed > 1 else ''} in this message could not be read: "
                     + ("Microsoft gives a picture in a chat with people outside the company only to someone in the chat, and the Teams card "
                        "reads as an app. Press Sign in with Microsoft on the Teams card to read Teams as you, and pictures like this come "
                        "through. Until then, open it in Teams to see it.]" if not as_him else
                        "Microsoft refused the download for this chat (403). Open it in Teams to see it.]"))
        common = {'external_id': f'teams:{cid}:{m["id"]}', 'channel': 'teams',
                  'subject': topic or (f'Teams chat with {name}' if kind == 'oneOnOne' else f'Teams {kind}'),
                  'body': body[:20000], 'conversation_id': f'teams:{cid}',
                  'sent_at': _local(m.get('createdDateTime') or ''), 'source_link': m.get('webUrl'),
                  'source_name': upn}
        # Graph's own chat type, not who has spoken; and whether the sender is staff of the owner's own organisation
        # (senders._chat_known): the directory's own word first - the message's from.user often carries only id and name -
        # then the message's tenant. Recorded only when told, so a line nobody could judge is re-resolved on read (teams_org).
        org = org_member(users.get(('user', user['id'])) or {}, upn.rsplit('@', 1)[-1] if '@' in upn else '')
        if org is None and tenant and user.get('tenantId'): org = teams_internal(user, tenant, users.get(('guest', user['id']), False))
        meta = {**({'dm': True} if kind == 'oneOnOne' else {}), **({'internal': org} if org is not None else {}),
                # ...and which organisation they are in, whenever Graph says: what "Trust their organisation" is matched on
                **({'tenant': str(user['tenantId']).lower()} if user.get('tenantId') else {}),
                # ...and the addresses a chat line puts behind words ("the form is here"), as a mail's are: _clean keeps only the words
                **links_meta(raw_html)}
        if meta: common['mail_meta'] = meta
        if org and user['id'] != me: store.remember_trust('teams', (addr or f"teams:{user['id']}").lower(), ORG_REASON)
        if user['id'] == me:                       # your own chat lines are context, never work
            n += ingest_own_message(store, {**common, 'from_name': 'You', 'from_email': upn},
                                    'your message in this chat - kept for context', keep_unmatched=True)
            continue
        # no address (the lookup failed): the Graph id, never the shared 'Teams user' every failed lookup wears
        out = arrive(store, {**common, 'from_name': name, 'from_email': addr or f"teams:{user['id']}",
                             **({'reply_to': q} if (q := teams_quote(tok, cid, m)) else {})}, atts, llm=llm, file_only=file_only, ext=f'teams:{m["id"]}')
        n += out['status'] != 'duplicate'
        if cid: touched.add(cid)
    for cid in touched if read_it else ():
        mark_chat_read(tok, upn, cid, me)
    if state is not None and len(seen) > 500: state['seen'] = dict(sorted(seen.items(), key=lambda kv: kv[1])[-500:])
    return n


# ...AND A LATE ONE IS NEVER SILENT. Each poll lists the chats once (their last message's preview, no history) and counts the ones whose
# last message is older than the grace and newer than anything the feed handed over for that chat - Microsoft has it, Taskuary has not
# been given it yet. The line goes on the card and the bell by the card's own error road (_poll_one), and goes when they come in.
BEHIND, BEHIND_GRACE = 'Teams messages are behind', timedelta(minutes=15)
# ...AND READ FROM THE CHAT LIST ITSELF (the owner, 2026-11-13: a colleague's ask sat in a group chat all morning while the export handed
# over nothing, and "behind" was all the card could say). The list's preview of a chat's last message IS that message - its id, sender,
# words and time - so one past the grace is taken from there, by the same road as every Teams message; the export's copy, when it comes,
# is the same id and a duplicate. Per-chat history is no way round: an app is refused a group thread it is not a member of (403)
def teams_late(store, tok, upn, state, user=False) -> list | None:
    "The last messages of the chats Microsoft's export has not handed over past the grace, as messages (with `chatId`); None: the list failed."
    url = f'{GRAPH}/me/chats' if user else f'{GRAPH}/users/{upn}/chats'
    try:
        r = requests.get(url, headers={'Authorization': f'Bearer {tok}'}, timeout=45,
                         params={'$top': 50, '$expand': 'lastMessagePreview', '$orderby': 'lastMessagePreview/createdDateTime desc'})
        r.raise_for_status(); rows = r.json().get('value') or []
    except Exception as e:
        logger.info(f'teams {upn}: the chat list for the behind check could not be read - {e}'); return None
    seen, edge, start = state.get('seen') or {}, _utc(datetime.now() - BEHIND_GRACE), str(state.get('from') or '')
    def late(ch):
        p = ch.get('lastMessagePreview') or {}
        at = str(p.get('createdDateTime') or '')
        if not (start < at <= edge) or p.get('isDeleted') or p.get('messageType') not in (None, 'message'): return False
        if not ((p.get('from') or {}).get('user')): return False        # a bot's or the system's line is never a message here
        return at > str(seen.get(ch.get('id')) or '') and not store.message_exists(f"teams:{ch.get('id')}:{p.get('id')}")
    return [{**ch['lastMessagePreview'], 'chatId': ch.get('id'), 'messageType': ch['lastMessagePreview'].get('messageType') or 'message'}
            for ch in rows if late(ch)]
def behind_line(store, late) -> str:
    "'' when every late message is in now; else the line that says how many chats are still behind."
    k = len({m['chatId'] for m in late or () if not store.message_exists(f"teams:{m['chatId']}:{m.get('id')}")})
    return f"{BEHIND}: {plural(k, 'chat')} newer than what came in - Microsoft has not handed them over yet" if k else ''


# Four chat servers that behave exactly like Discord - one watched room per source, and a
# reply can go back. Named here rather than imported so the module stays lazy (chatservers
# is loaded only when a card of one of these types is actually reached).
CHAT_SERVERS = ('mattermost', 'rocketchat', 'matrix', 'google_chat')
# Every card whose Test is one real call through its own executor. Named as sets because the
# dispatcher below used to list four of them by hand, and a card added without a branch here
# answers "no test for connector type 'x'" - a working connector that looks broken.
PAGE_READERS = ('firecrawl', 'reader', 'scrapingbee')
RESEARCH = ('exa', 'tavily', 'brave_search', 'serpapi', 'serper', 'apify') + PAGE_READERS
READS = tuple(json.loads((__import__('pathlib').Path(__file__).with_name('apireads.json')).read_text(encoding='utf-8'))['services'])
NOSQL = ('mongodb', 'redis', 'neo4j')                  # nosql.py: reads only, each engine its own way
DB_ENGINES = ('postgresql', 'mysql', 'clickhouse', 'snowflake', 'bigquery', 'cockroachdb', 'oracle', 'duckdb')

CH2SRC = {'outlook': 'email', 'teams': 'teams', 'slack': 'slack', 'github': 'github',
          'telegram': 'telegram', 'whatsapp': 'whatsapp', 'imessage': 'imessage',
          'gmail': 'email', 'imap': 'email',
          'jira': 'jira', 'asana': 'asana', 'monday': 'monday',
          'clickup': 'clickup', 'todoist': 'todoist',
          'gitlab': 'gitlab', 'azdo': 'azdo', 'linear': 'linear', 'trello': 'trello',
          'notion': 'notion', 'discord': 'discord', 'sentry': 'sentry', 'pagerduty': 'pagerduty',
          'mattermost': 'mattermost', 'rocketchat': 'rocketchat', 'matrix': 'matrix',
          'google_chat': 'google_chat', **{t: t for t in INBOXES},
          **{t: meetings.CHANNEL for t in meetings.NAMES if t != 'teams'},      # a finished meeting, whichever card heard it (meetings.py)
          # cloud objects are DISCOVERED sources: each carries its own mode (report/feed/tasks/off)
          'aws': 'aws', 'azure': 'azure'}
# One small mark per source, so a brief's line says where it came from without an '[Outlook mail]' label (the owner,
# 2026-11-02: "these should be emojis?"). Keyed by the channel a row lands in (CH2SRC's values); anything unnamed is 🔗.
CH_ICON = {'email': '✉️', 'teams': '👥', 'calendar': '🗓️', meetings.CHANNEL: '🎙️', 'github': '🔧', 'gitlab': '🔧', 'azdo': '🔧',
           **dict.fromkeys(('slack', 'whatsapp', 'telegram', 'imessage', 'discord', 'mattermost', 'rocketchat', 'matrix', 'google_chat', 'sms'), '💬'),
           **dict.fromkeys(('jira', 'asana', 'monday', 'clickup', 'todoist', 'linear', 'trello', 'notion'), '📋'),
           'sentry': '🚨', 'pagerduty': '🚨', **dict.fromkeys(INBOXES, '📋')}
def ch_icon(ch) -> str: return CH_ICON.get(str(ch or 'email'), '🔗')
# A cloud object's mode lives on the SOURCE, not the connector - one bucket can feed the
# Timeline while the next is only a report. 'report' (the default) polls nothing at all.
CLOUD = ('aws', 'azure')
# Connections polled ONCE per connector: their cursor lives on the connector (telegram's
# getUpdates offset, whatsapp's bridge seq) or their API is 'assigned to me' with no
# per-source dimension at all. Their source row is a label, so the poll must not depend
# on one existing - see poll_channels.
PER_CONNECTOR = ('telegram', 'whatsapp', 'imessage', 'jira', 'asana', 'monday', 'clickup', 'todoist',
                 'gitlab', 'azdo', 'linear', 'trello', 'notion', 'sentry', 'pagerduty', *INBOXES)

def _cloud_explicit(store, channel) -> bool:
    """Any discovered object set to feed or tasks? Then the connector is polled even
    without a trigger/feed role - the per-object picker carries the intent, the same deal
    github's per-repo pickers get."""
    return any(json.loads(s.get('ConfigJson') or '{}').get('mode') in ('feed', 'tasks')
               for s in store.list_sources() if s['Channel'] == channel)


def gh_modes(src: dict, file_only: bool, roles: set | None = None) -> tuple:
    """(issues_mode, prs_mode) for a repo. An EXPLICIT picker beats the connector's role -
    'issues: tasks' means tasks even on a tool-only card; unconfigured kinds follow the role,
    and PRs default off. One place, because the poller needs the same answer as the ingest
    to know whether this source was even looked at."""
    try: modes = json.loads(src.get('ConfigJson') or '{}')
    except ValueError: modes = {}
    default_mode = ('tasks' if 'trigger' in roles else 'feed' if 'feed' in roles else 'off') \
                   if roles is not None else ('feed' if file_only else 'tasks')
    return (modes.get('issues') or default_mode, modes.get('prs') or 'off')


# Who may start a coding agent by themselves, per repo - the source's 'auto' picker, keyed on
# GitHub's own author_association. Everyone else's items still become tasks (in 'tasks' mode)
# and wait for the owner to promote them. Default off: a public repo would otherwise start an
# agent per drive-by PR (the session cap still holds, but a queue full of strangers is not
# what the cap is for). The Connections card warns before switching a PUBLIC repo on.
from .github import TEAM as GH_TEAM
GH_AUTO = {'off': (), 'team': GH_TEAM, 'contributors': GH_TEAM + ('CONTRIBUTOR',), 'anyone': None}


def gh_auto_ok(src: dict, association: str) -> bool:
    try: mode = json.loads((src or {}).get('ConfigJson') or '{}').get('auto') or 'off'
    except ValueError: mode = 'off'
    allowed = GH_AUTO.get(mode, ())
    return allowed is None or (association or 'NONE').upper() in allowed


def gh_source(store, repo: str) -> dict | None:
    """The row that says whom `repo` lets start an agent. A repository two connections list has two rows, and whichever polled first decided:
    the one nobody set read as "nobody", and the owner's own follow-up reached no agent. A row still polled and set speaks for the repository -
    the strictest, where two are set."""
    def rank(s):
        try: mode = json.loads(s.get('ConfigJson') or '{}').get('auto')
        except ValueError: mode = 'off'
        return not s.get('Active'), len(GH_AUTO) if not mode else list(GH_AUTO).index(mode) if mode in GH_AUTO else 0
    return min((s for s in store.list_sources(active_only=False) if s['Channel'] == 'github' and s['Address'] == repo), key=rank, default=None)


def gh_login(store, tok: str) -> str:
    """The login this token acts as, cached. Needed to tell Taskuary's OWN comments from a
    person's: the hub posts on issues itself (outbound.comment_issue), so without this it reads
    its own reply on the next poll, triages it, and can answer itself."""
    me = str(store.get_setting('github_login') or '')
    if me: return me
    from . import github
    try: me = github.whoami(tok)
    except Exception as e:
        logger.warning(f'github: could not read our own login ({e}) - own comments may read as a stranger')
        return ''
    if me: store.set_setting('github_login', me, 'github')
    return me


def close_upstream_ended(store, tid: int, said: str, actor: str = 'router'):
    """Close a task whose upstream item is over - through the NORMAL ending, not a status flip.

    wrap() is the same call the Done button makes: the report is written, the transcript becomes
    an artifact, proposals become reviews. The cause is said ONCE, as the router's own line on the
    task (ended_line) - a status beside the agent's write-up, never inside it. It used to ride in
    as the wrap's LAST MESSAGE, so a PR the agent itself merged got a second report whose
    "last message" was this sentence, and the card swapped the agent's account of the merge for
    "was merged on GitHub" a few seconds after showing it (2026-10-12). A task that never had a
    session has nothing to wrap ('nothing to wrap up') - that refusal is expected, and must not
    leave the dead task sitting in the work list.
    `actor`: whose act ended the item - what a card waiting on it is answered by. THE CLOSE IS THE ROUTER'S whoever that was, unread till Next:
    nobody pressed Mark done here (the owner, 2026-12-29: "any taks that is closed it's not considred "read" until we click next")."""
    from . import wrapup, proposals, concierge, terminal as term, verdicts
    # said once: a task kept open below for its unsent reply meets this ending again on a later poll
    if not any(c.get('Body') == said for c in store.list_comments(tid)): store.add_comment(tid, 'router', 'agent', said)
    # a close-out waiting on the owner (close the issue, merge) is answered by the upstream ending itself
    from .card import pending as pending_card
    rv = pending_card(store, tid, 'closeout')
    ended = lambda r: verdicts.upstream(store, r, actor, 'the item ended upstream')
    held = ended(rv) if rv else False
    # ...but NOT UNDER WORK STILL LIVE ON IT (the owner, 2026-11-01: "If anything still working never close the task automatically"): an
    # agent at its prompt, a routine - the task stays open, and a later poll meets this ending again once nothing is
    from . import workerstate as ws
    if ws.live_work(store, tid):
        if rv: verdicts.told(store, rv, actor, held)
        return False
    # ...and a merged or closed item is FINISHED, a thank-you drafted beside it included: it closes, and closing retires
    # the unsent draft (the owner, 2026-09-28: "if they were merged in, they should just close")
    # A SESSION ALREADY SAVED IS NOT WRAPPED AGAIN: its write-up is on the task, and a second one read the same transcript
    # with no agent left to speak, so its last message could only be ours. The draft it left is decided, kept to read.
    live = getattr(term.session_for(tid, store), 'alive', False)
    if term.SAVED in str((store.get_task(tid) or {}).get('Tags') or '') and not live:
        for r in store.list_reviews('pending'):
            if r.get('TaskId') == tid and r.get('Kind') not in ('action', 'slot'):
                ended(r)
        concierge.close_task(store, tid, 'router', save=False, read=False)
        return
    # ...and a wrap that cannot run closes through the one close all the same, so nothing it left waits on a closed task
    try:
        wrapup.wrap(store, tid, close=True, actor='router', no_reply=True)   # a merged PR owes nobody a reply (A21)
    except ValueError as e:
        logger.info(f'TQ-{tid:04d}: nothing to wrap up ({e}) - closing it plainly')
        concierge.close_task(store, tid, 'router', save=False, read=False)
    except Exception as e:
        logger.warning(f'TQ-{tid:04d}: the ending failed ({e}) - closing it plainly')
        concierge.close_task(store, tid, 'router', save=False, read=False)


ENDED_SAID = 'so there is nothing left to do here.'


def ended_line(store, tid: int, comments: list = None):
    """What ended this task upstream - the router's own line ("... was merged on GitHub ..., so there is nothing left to
    do here.") and when it was said - or None. A STATUS beside the agent's write-up: the Agent work card adds it, Close
    out says it instead of offering a reply nobody is owed."""
    c = next((c for c in reversed(comments if comments is not None else store.list_comments(tid))
              if c.get('Actor') == 'router' and str(c.get('Body') or '').endswith(ENDED_SAID)), None)
    return {'text': c['Body'], 'at': c.get('CreatedAt')} if c else None


def heal_upstream_ended(store) -> list:
    """Close the tasks an ended item already said were over but that stayed open. Your own merge used to hold its task
    for an unsent thank-you, and the poll reads only items changed since it last ran - so a PR merged before the fix was
    never read again and its task sat at "ready to close out" for good (the owner, 2026-09-28). The sync's own comment
    on the task is the evidence; nothing is asked of GitHub. Returns the tasks it closed."""
    closed = []
    for t in store.list_tasks(active_only=True):
        # the Board's list keeps TODAY's finished tasks too: re-closing them wrote a fresh AI report and two comments on
        # every launch, and eight of them held the first page back a minute (the owner, 2026-09-28)
        if t.get('Status') in ('done', 'dropped'): continue
        said = (ended_line(store, t['TaskId']) or {}).get('text')
        if not said: continue
        if close_upstream_ended(store, t['TaskId'], said, 'owner' if said.startswith('You ') else 'router') is False: continue
        closed.append(t['TaskId'])
    if closed: logger.info(f"github: closed {len(closed)} task(s) whose item had already ended: {closed}")
    return closed


def _gh_ended(store, item: dict, base: str, repo: str, tok: str = None) -> int:
    """The item this task came from is over - it was closed or merged upstream.

    The work is moot whatever state the task is in, so it leaves the work list rather than
    waiting for somebody to notice (the owner: the work tab holds only LIVE work). The cause is
    said on the task, because a task that closes itself and does not say why is worse than one
    that stayed open. Deliberately deterministic: no model is asked to infer an ending from a
    fact GitHub stated outright."""
    tid = store.task_for_conversation(base)
    if not tid: return 0
    t = store.get_task(tid) or {}
    if t.get('Status') in ('done', 'dropped'): return 0
    # the issues list carries a PR's merge under pull_request.merged_at, not at the top: every merge read as 'closed'
    what = 'merged' if item.get('merged_at') or (item.get('pull_request') or {}).get('merged_at') else 'closed'
    kind = 'pull request' if 'pull_request' in item else 'issue'
    said = (f"The {kind} this task came from was {what} on GitHub "
            f"({repo}#{item['number']}), so there is nothing left to do here.")
    # ...said as the owner's where they ended it - and it waits for their Next all the same (close_upstream_ended)
    from . import github, whoami
    try: who = github.closed_by(tok, repo, item['number']).lower() if tok else ''
    except Exception as e:
        logger.warning(f'github: who ended {base} could not be read ({e})'); who = ''
    mine = bool(who and who in whoami.github_logins(store))
    if mine: said = f"You {what} this {kind} on GitHub ({repo}#{item['number']}), so there is nothing left to do here."
    # ONE ITEM OF A BATCH: its line settles, and the batch closes only when none is left (batch.py) - closing the task
    # here would end three other pull requests nobody had looked at
    from . import batch
    if batch.is_batch(store, tid):
        batch.ended(store, tid, base, f"{'You' if mine else 'It was'} {what}{' it' if mine else ''} on GitHub.", 'owner' if mine else 'router')
        return 0
    close_upstream_ended(store, tid, said, 'owner' if mine else 'router')
    logger.info(f'github: {base} was {what} - closed TQ-{tid:04d}')
    return 0


def _gh_comments(store, src: dict, tok: str, repo: str, item: dict, base: str, llm, file_only: bool, own_only: bool = False,
                 since=None, about: str = '') -> int:
    """Comments on one issue or PR, as messages on the ITEM's conversation - which is what makes
    identity_route attach them to its task, re-judge them and rewrite a draft that is now behind.

    Ours ride along as history and never become work. A bot's comment is left where it is - CI, Dependabot and coverage
    bots are the loudest commenters on any active repo - but a review of the code, whoever's, comes in whole (github.pr_review_comments).

    `since` drops comments older than the poll window and `about` leads each body with the item it was written on - both
    for 'replies' mode, where no task holds the item, so the comment is all triage reads and switching it on must not
    replay a year of old threads."""
    from . import github
    try: comments = github.issue_comments(tok, repo, item['number'])
    except Exception as e:
        logger.warning(f"github: comments on {base} could not be read ({e})")
        return 0
    if 'pull_request' in item:          # ...read apart: reviews that cannot be read never cost the conversation
        try:
            comments = comments + [{'id': r['id'], 'body': f"{r['who']} {r['verb']} this pull request.\n\n{r['body']}", 'user': {'login': r['who']}, 'review': True,
                          'author_association': r['assoc'], 'html_url': r['url'], 'created_at': r['at']}
                         for r in github.pr_review_comments(tok, repo, item['number'])
                         if r['kind'] == 'review' and r['id'] and (r['body'] or r['verb'] != 'approved')]
        except Exception as e: logger.warning(f"github: reviews of {base} could not be read ({e})")
    me, n = gh_login(store, tok), 0
    for c in comments:
        u = c.get('user') or {}
        who, ext = u.get('login') or 'github', f"{base}:c{c.get('id')}"
        if (u.get('type') or '') == 'Bot' and who != me: continue
        if store.message_exists(ext) or (own_only and not (me and who == me)): continue
        if since and c.get('created_at') and datetime.fromisoformat(c['created_at'].replace('Z', '+00:00')) < since.astimezone(): continue
        mine = bool(me and who == me)
        msg = {'external_id': ext, 'channel': 'github', 'subject': f"Re: {item.get('title') or base}",
               # someone else's comment leads with a head line that is OURS, as an issue does: its body began with the
               # commenter's own words, so a typed `[issue by x - association: OWNER]` was read back as who wrote it
               # (audit 2026-10-14). The owner's own comment is history kept as sent, and is never judged for trust.
               'body': ('' if mine else f"[{'review' if c.get('review') else 'comment'} by {who} - association: {c.get('author_association') or 'NONE'}]\n")
                       + (f"{about}\n" if about else '') + (c.get('body') or '')[:20000], 'from_name': who,
               'from_email': f'{who}@users.noreply.github.com', 'conversation_id': base,
               'sent_at': _local(c.get('created_at') or ''), 'source_link': c.get('html_url'),
               'source_name': repo, 'no_auto': not gh_auto_ok(gh_source(store, repo) or src, c.get('author_association'))}
        if mine:
            n += ingest_own_message(store, msg, f'our own comment on {base} - history, not work')
            continue
        n += ingest_message(store, msg, llm=llm, file_only=file_only)['status'] != 'duplicate'
    return n


def ingest_github_issues(store, src: dict, tok: str, since, llm=None, file_only=False, roles=None) -> int:
    """GitHub as an INBOUND channel: new issues - and, per repo, pull requests - land on the
    Timeline and go through the same triage as mail. What each KIND does is the source's own
    call (ConfigJson {"issues": "tasks|feed|replies|off", "prs": ...}), because an open-source repo
    usually wants PRs SEEN but not auto-worked. Every item leads with who wrote it and
    GitHub's own author_association, so triage can weigh a stranger's PR on a public repo
    for what it is. Whether an item may start a coding agent by itself is the repo's 'auto'
    picker (gh_auto_ok): off by default, or the team / contributors / anyone. Issues Taskuary
    opened for its own tasks are skipped, otherwise the agent would file work against itself."""
    repo = src['Address']
    issues_mode, prs_mode = gh_modes(src, file_only, roles)
    if issues_mode == 'off' and prs_mode == 'off': return 0
    n = 0
    from . import github
    body_images, list_items = github.body_images, github.list_items
    # state='all', because a CLOSURE IS SILENCE. With state='open' an item that closes simply
    # stops being returned - there is no event, and the task it opened sat in the work list for
    # good (the owner, 2026-09-15, on the closed PR behind TQ-0550). Asking for all of them is
    # what makes the ending arrive; _gh_ended below is what acts on it.
    from .ci import opened
    ours = opened(store, repo)
    for i in reversed(list_items(tok, repo, since=since.astimezone().isoformat(), state='all')):
        is_pr = 'pull_request' in i
        if is_pr and i.get('number') in ours: continue
        mode = prs_mode if is_pr else issues_mode
        if mode == 'off': continue
        who = (i.get('user') or {}).get('login') or 'github'
        # WHO is asking is part of the ask on a public repo - triage reads this line first
        head = f"[{'pull request' if is_pr else 'issue'} by {who} - association: {i.get('author_association') or 'NONE'}]"
        base = f"gh:{repo}#{i['number']}"
        subject = f"{repo}#{i['number']} {i.get('title') or ''}".strip()
        body = f"{head}\n{(i.get('body') or '(no description)')[:20000]}"
        known = store.message_by_external(base) or store.task_for_conversation(base)
        if (i.get('state') or 'open') != 'open':
            # an ending we never saw begin is history: a backfill reaches items closed long
            # before Taskuary existed, and none of those is a job for anybody
            if known:
                # ...and what WE said on it before it ended comes back first: an agent that comments and merges in one go
                # left its comment unread for good, because an ended item's conversation was never read again (2026-10-12)
                tid = store.task_for_conversation(base)
                if tid and (store.get_task(tid) or {}).get('Status') not in ('done', 'dropped'):
                    n += _gh_comments(store, src, tok, repo, i, base, llm, True, own_only=True)
                n += _gh_ended(store, i, base, repo, tok)
            continue
        # REPLIES ONLY: the issues are the owner's own notes - to themselves, to contributors - and none of them is work,
        # but a person answering on one ("could you assign this to me?") is somebody asking (the owner, 2026-10-12)
        if mode == 'replies':
            about = (f"[comment on {'pull request' if is_pr else 'issue'} {repo}#{i['number']} \"{i.get('title') or ''}\" "
                     f"by {who}: {(i.get('body') or '')[:600]}]")
            n += _gh_comments(store, src, tok, repo, i, base, llm, False, since=since, about=about)
            continue
        # a robot filing its own chore (a downloads chart, a dependency bump) is not somebody
        # asking the owner for something - the same rule its comments get
        if ((i.get('user') or {}).get('type') or '') == 'Bot': continue
        # the conversation on the item is where "what changed" usually lives; the body is only
        # what somebody meant to say the day they filed it
        n += _gh_comments(store, src, tok, repo, i, base, llm, mode == 'feed')
        if seen_before(store, base, subject, body): continue
        own = edited_words(store, base, body)       # an edit shows what it added, not the whole PR again
        out = ingest_message(store, {
            **({'own_text': own} if own else {}),
            'external_id': rev_id(base, subject, body), 'channel': 'github',
            'subject': subject, 'body': body,
            'from_name': who, 'from_email': f'{who}@users.noreply.github.com',
            'conversation_id': base, 'sent_at': _local(i.get('updated_at') or ''),
            'source_link': i.get('html_url'), 'source_name': repo,
            # the screenshot IS the report: read it before the row exists, or the classifier
            # judges an issue template whose headings are empty (see images_for_triage above)
            'images': (body_images(tok, i.get('body') or '')
                       if str(store.get_setting('vision_enabled') or '1') == '1' else []),
            'no_auto': not gh_auto_ok(gh_source(store, repo) or src, i.get('author_association'))},
            llm=llm, file_only=mode == 'feed')
        n += out['status'] != 'duplicate'
    return n


def _repo_error(e) -> str:
    """A poll failure in words the owner can act on. A 404 is not a hiccup to retry: the repo was
    renamed, deleted, or the token stopped being able to see it, and only a person can fix that."""
    text = str(e)
    if '404' in text or 'Not Found' in text:
        return 'no such repository - it was renamed or deleted, or this token cannot see it'
    if '403' in text or 'rate limit' in text.lower(): return 'GitHub refused the read (permissions or rate limit)'
    return text[:160]


def _gh_explicit(store, connector_id) -> bool:
    """A live picker on THIS card carries trigger intent, whatever its role says."""
    for s in store.list_sources():
        if s['Channel'] != 'github' or s.get('ConnectorId') != connector_id: continue
        try: m = json.loads(s.get('ConfigJson') or '{}')
        except ValueError: m = {}
        if {'tasks', 'feed', 'replies'} & {m.get('issues'), m.get('prs')}: return True
    return False


# ── "the hub has read this" ─────────────────────────────────────────────────────────────
# Each card's own choice (filing.read_mode) decides whether what the funnel takes in is marked read THERE, so the mailbox
# and the chat list stop showing work the funnel already took. Every marker is best-effort by design: a missing consent
# (Graph wants Mail.ReadWrite, Slack conversations.mark) must never cost the ingest that already succeeded, so failures
# are logged and swallowed. Protocols with no read state for a bot - Telegram, Discord, the trackers - have no marker.
def mark_mail_read(tok: str, upn: str, graph_id: str):
    """The one Graph call that marks a mail read (Mail.ReadWrite); raises, so each caller decides what a refusal costs."""
    requests.patch(f'{GRAPH}/users/{upn}/messages/{graph_id}', timeout=20,
                   headers={'Authorization': f'Bearer {tok}'}, json={'isRead': True}).raise_for_status()


def mark_chat_read(tok: str, upn: str, chat_id: str, user_id: str = ''):
    """Teams reads a CHAT, not a message - Graph offers no per-message read state. The body
    wants the directory OBJECT ID, which the poller already looked up for 'is this me'."""
    try:
        requests.post(f'{GRAPH}/users/{upn}/chats/{chat_id}/markChatReadForUser', timeout=20,
                      headers={'Authorization': f'Bearer {tok}'},
                      json={'user': {'id': user_id or upn}}).raise_for_status()
    except Exception as e: logger.warning(f'marking chat {chat_id} read failed: {e}')


def mark_slack_read(tok: str, channel: str, ts: str):
    try: _slack(tok, 'conversations.mark', post=True, channel=channel, ts=ts)
    except Exception as e: logger.warning(f'marking slack {channel} read failed: {e}')


# Every poll reaches back a little PAST its own watermark, and this is not belt-and-braces -
# without it a message that arrives moments before a poll is lost for good. Graph's
# getAllMessages/delta is eventually consistent: a Teams message sent at 15:29:11 was not yet
# in the delta when the 15:29:19 poll asked for it, so that poll saw nothing and moved the
# watermark to 15:29:19 anyway - eight seconds PAST the message. Every later poll asked for
# "newer than 15:29:19" and the message was permanently on the wrong side of the line. Nobody
# would ever have found it by re-syncing, because re-syncing is what buried it.
#
# Every channel here works the same way (a watermark that jumps to now), so every channel had
# the same hole. Re-reading a few minutes is free: ingest_message dedupes on external_id in its
# FIRST line, before policies and before any AI call.
POLL_OVERLAP = timedelta(minutes=5)
# The same hedge at startup scale. A watermark that jumped to `now` while the mail behind it was
# still eventually-consistent hides that mail for good (the Richard Lowe case above), and a
# shutdown is exactly when nobody is polling to catch it. So the catch-up reaches back PAST the
# watermark - but by this, not by a rounded-up day: asking for 24h after 8.75h closed pulled 272
# messages the database already had, to keep 93 (the owner's mailbox, 2026-09-17).
STARTUP_OVERLAP = timedelta(hours=1)


def _since(s, backfill_hours: float = 0, first_hours: float = 24):
    """How far back to ask this source for. `backfill_hours` WIDENS the window without moving the
    watermark - what the app does on startup, because whatever arrived while it was shut down was
    never polled by anyone, and 'since I last ran' is the wrong question after a weekend off.
    A source with no watermark yet is a first read and goes back `first_hours` (first_read_hours)."""
    last = (datetime.fromisoformat(s['LastPolledAt'].replace(' ', 'T')) - POLL_OVERLAP
            if s.get('LastPolledAt') else datetime.now() - timedelta(hours=first_hours))
    return min(last, datetime.now() - timedelta(hours=backfill_hours)) if backfill_hours else last


# A FIRST READ GOES BACK THE CATCH-UP WINDOW, whatever started it (the owner, 2026-11-10: "it says connected but it's not going
# back whatever the period is to sync it"). Only startup passed a window; Sync now and a new card's own first read passed none, so
# a source with no watermark fell to a fixed day and an IMAP box with no UID cursor to SINCE yesterday. One rule for every reader.
SINCELESS = ('telegram', 'whatsapp', 'imessage')     # these ask for what is pending, never for a date: nothing to go back on


# ...AND HOW FAR IS THE CONNECTION'S OWN CHOICE (the owner, 2026-11-10: "first sync should be 3 days.. or you can make drop down"): its card's
# "How far back to bring in" (`first_days` on its config) while its first read is due, else the catch-up window the owner set
FIRST_DAYS, FIRST_DEFAULT = (1, 3, 7, 14, 30), 3
def first_read_hours(store, c=None) -> float:
    """The window a never-read source of card `c` is asked for: the card's own choice, else the catch-up window the owner set (Settings >
    Sync & startup, 3 days as shipped), and 3 days when that is off - a first sync is 3 days (the owner, 2026-11-10)."""
    days = 0
    for raw in ((lambda: _cfg(c).get('first_days')) if c else (lambda: 0), lambda: store.get_setting('startup_sync_days')):
        try: days = int(raw() or 0)
        except (TypeError, ValueError): days = 0
        if days > 0: break
    return (days if days > 0 else FIRST_DEFAULT) * 24


def reads_back(store, c, sources=None, unsourced: bool = False) -> bool:
    """Whether the next read of card `c` is a first read that goes back the window: a source of its own with no watermark yet.
    `sources`: the sources already read, for a caller asking of every card at once. `unsourced`: a card still being connected, with
    no mailbox or chat of its own yet, counts too - its first read is still ahead (the card's How far back)."""
    if c['Type'] in SINCELESS or CH2SRC.get(c['Type'], meetings.CHANNEL) == meetings.CHANNEL: return False      # ...a meeting comes in from the switch on
    mine = [s for s in (store.list_sources() if sources is None else sources) if s['Channel'] == CH2SRC[c['Type']] and s.get('ConnectorId') == c['ConnectorId']]
    return any(not s.get('LastPolledAt') for s in mine) or (not mine and (unsourced or c['Type'] in PER_CONNECTOR))


class _Writer:
    """One thread talks to SQLite; connector polls wait on HTTP in others.

    WAL still wants a single writer. Outlook vs Slack vs GitHub waits do not share a
    conversation, so they overlap. Every store call from a worker hops onto this thread
    and waits. Drain stays on the poll thread, after this closes, and is still sequential.
    """
    def __init__(self, store):
        self._store, self._q, self._gate, self._closed = store, queue.Queue(), threading.Lock(), False
        self._t = threading.Thread(target=self._loop, daemon=True, name='taskuary-sqlite')
        self._t.start()
        self.ident = self._t.ident

    def _loop(self):
        while True:
            item = self._q.get()
            if item is None: return
            fn, box, ev = item
            try: box['r'] = fn()
            except Exception as e: box['e'] = e
            finally: ev.set()

    def _hop(self, fn):
        # ...RUN HERE, NOT HOPPED, where waiting on the writer's thread could never end (the owner's live app, 2026-12-09: hung on restart):
        # a thread that holds the store's lock (`with store.lock`, reached through this hop) waited on this thread while it waited on that lock;
        # this thread asking itself waits on itself; and a hop kept past the poll (an agent's session it started) waits on a queue nobody reads
        lk = getattr(self._store, 'lock', None)
        if threading.get_ident() == self.ident or (lk is not None and lk._is_owned()): return fn()
        box, ev = {}, threading.Event()
        with self._gate:
            if self._closed: return fn()
            self._q.put((fn, box, ev))
        ev.wait()
        if 'e' in box: raise box['e']
        return box.get('r')

    def do(self, fn): return self._hop(fn)

    def __getattr__(self, name):
        attr = getattr(self._store, name)
        # ...only the store's own methods hop: its connection is callable too, and handed back as a hop it was a bare function - a re-plan that
        # read the chat through it failed "'function' object has no attribute 'execute'" and took the chat's card writer down (2026-12-08)
        if getattr(attr, '__self__', None) is not self._store: return attr
        return lambda *a, **k: self._hop(lambda: attr(*a, **k))

    def close(self):
        with self._gate: self._closed = True; self._q.put(None)
        self._t.join(timeout=30)


def _reads(store, c) -> bool:
    "Is this card itself polled: its Inbound switch - or a chat on it that carries the Assistant (the phone) or is bound to an agent."
    from . import agentchannels, remote_assistant
    from .store import roles_of
    return bool(roles_of(c) & {'trigger', 'feed'} or remote_assistant.polls(store, c) or agentchannels.polls(store, c))


def _poll_jobs(store, only=None):
    from .store import roles_of
    jobs = []
    for c in store.list_connectors():
        if not c['Active'] or c['Type'] not in CH2SRC: continue
        if only is not None and c['Type'] not in only: continue
        roles = roles_of(c)
        # trigger = becomes work; feed = shows on the timeline and stops there; neither = never
        # polled - EXCEPT github, where the per-repo issue/PR pickers carry the intent: two
        # switches where one reads as enough was a trap (a repo set to "PRs: tasks" on a
        # tool-only card, a Sync that pulled nothing, and no error anywhere).
        if (not _reads(store, c)
                and not (c['Type'] == 'github' and _gh_explicit(store, c['ConnectorId']))
                and not (c['Type'] in CLOUD and _cloud_explicit(store, CH2SRC[c['Type']]))
                and not meetings.on(c)): continue
        jobs.append((c, 'trigger' not in roles))
    return jobs


def _poll_one(store, c, file_only, backfill_hours, llm) -> int:
    """One connector. HTTP lives here; store writes go through whatever store was handed
    (the writer thread when polls overlap). Messages of one conversation still land in
    arrival order because a connector is one worker."""
    n, errors = 0, []      # errors: folders a mailbox could not finish - the card shows them, the poll goes on
    full = store.get_connector(c['ConnectorId'], with_secret=True)
    from . import filing
    read_it = filing.takes_read(full)      # this card's own choice: mark read at the source what it takes in
    first = first_read_hours(store, full)  # how far back a source with no watermark yet goes
    try:
        if c['Type'] == 'teams' and teamsweb.personal(full):       # Teams free: the card's browser, never Graph (teamsweb.py)
            mine = [x for x in store.list_sources() if x['Channel'] == 'teams' and x.get('ConnectorId') == c['ConnectorId']]
            n += teamsweb.poll(store, full, _since(mine[0] if mine else {}, backfill_hours, first), llm, file_only)
            for s in mine: store.touch_source(s['SourceId'])
            store.touch_connector(c['ConnectorId'])
            return n
        if meetings.on(c):                          # finished meetings (meetings.py): beside a Teams card's chats, all there is to any other's
            chats = c['Type'] == 'teams'
            n += meetings.poll(store, full, errors, llm, file_only and not chats)
            if not chats or not _reads(store, c):
                store.touch_connector(c['ConnectorId'], '; '.join(errors) or None)
                return n
        user = False                                # a person's own sign-in reads Teams chats by another road
        if c['Type'] in ('outlook', 'teams'):
            gcfg, gsec, _ = graph_creds(store, full)
            tok, user = graph_token(gcfg, gsec), gcfg.get('auth') == 'user'
        else:
            tok = full.get('Secret')
        # ── connections whose SOURCE ROW IS ONLY A MARKER poll once per connector, and
        # they must poll even with NO source row at all. This used to live inside the
        # per-source loop, so a Telegram card whose '*' marker was never created (Test
        # skipped) or was deleted polled NOTHING: getUpdates never ran, so no chat could
        # ever announce itself, and Sync now looked broken with no error anywhere.
        if c['Type'] in PER_CONNECTOR:
            mine = [x for x in store.list_sources()
                    if x['Channel'] == CH2SRC[c['Type']]
                    and (not x.get('ConnectorId') or x['ConnectorId'] == c['ConnectorId'])]
            since = _since(mine[0] if mine else {}, backfill_hours, first)
            # An edit to an earlier page during a long poll belongs in the next window.
            poll_started = datetime.now() if c['Type'] in ('jira', 'asana', 'monday', 'clickup') else None
            if c['Type'] in ('telegram', 'whatsapp'):
                from . import messengers
                poll = messengers.poll_telegram if c['Type'] == 'telegram' else messengers.poll_whatsapp
                n += poll(store, full, mine, llm, file_only)
                if c['Type'] == 'whatsapp':
                    from . import wabridge
                    wabridge.came_back()
                    if (down := wabridge.check_link(store, full)): errors.append(down)   # answering is not connected (TQ-1283)
            elif c['Type'] == 'imessage':
                from . import imessage
                n += imessage.poll(store, full, mine, llm, file_only)
            elif c['Type'] in ('jira', 'asana', 'monday', 'clickup', 'todoist'):
                from . import pm
                n += pm.poll(store, full, since, llm, file_only)
            elif c['Type'] in INBOXES:
                from . import inboxes
                n += inboxes.poll(store, full, since, llm, file_only)
            else:
                from . import devtools
                n += devtools.poll(store, full, since, llm, file_only)
            for s in mine:
                if poll_started is None:
                    store.touch_source(s['SourceId'])
                else:
                    store.touch_source(s['SourceId'], at=poll_started)
            store.touch_connector(c['ConnectorId'])
            return n
        if c['Type'] == 'slack':                    # a Slack channel bound to an agent is read on its own cursor, never triaged
            from . import agentchannels
            try: agentchannels.poll_slack(store, full, tok)
            except Exception as e: logger.warning(f'slack agent channels not read: {e}')
        for s in store.list_sources():
            if s['Channel'] != CH2SRC[c['Type']]: continue
            if c['Type'] == 'slack' and agentchannels.bound(store, 'slack', s['Address']): continue
            # a source belongs to ONE connector: outlook and an IMAP mailbox are both
            # channel 'email', and without this the Graph poller tried the Gmail address.
            # (Orphans are adopted at startup, so ownership is always present now.)
            if s.get('ConnectorId') and s['ConnectorId'] != c['ConnectorId']: continue
            since = _since(s, backfill_hours, first)
            if c['Type'] == 'outlook':
                since_iso = since.astimezone().isoformat()
                identity = _mail_identity(s)
                cursor, basis = _mail_progress(s, since_iso)
                if basis:
                    cycle_since, through = basis['since'], basis['through']
                else:
                    cycle_since, through = since_iso, _mail_cutoff()
                    basis = {**identity, 'since': cycle_since, 'through': through}
                expect_fields = {key: identity[key]
                                 for key in ('LastPolledAt', 'Address', 'ConnectorId', 'Active', 'Channel')}
                expect_config = {'folders': identity['folders']}
                def save():
                    config_set = {'mail_cursor_basis': dict(basis)}
                    config_remove = ['mail_cursor_skip', 'mail_cursor_marker']
                    if cursor: config_set['mail_cursor'] = dict(cursor)
                    else: config_remove.append('mail_cursor')
                    if not store.patch_source_poll_state(
                            s['SourceId'], config_set=config_set, config_remove=tuple(config_remove),
                            expect_fields=expect_fields, expect_config=expect_config):
                        raise _MailSourceChanged('source changed while Outlook catch-up was running')
                history_pending = {}
                def inbound(folder):
                    def take(m) -> int:
                        frm = (m.get('from') or {}).get('emailAddress') or {}
                        if (frm.get('address') or '').lower() == s['Address'].lower():
                            return 0   # the mailbox's own mail (moved copies, self-sends) is never inbound work
                        # a thread whose history was never completed here (new, stored before this feature, or a failed
                        # attempt) is completed from the provider after the new mail lands - listed first, only the
                        # missing bodies fetched, and never again once complete (chains.py, PW-009/010)
                        from . import chains   # chains imports this module; the loop stays one-way at import time
                        conv = m.get('conversationId')
                        fresh_thread = bool(conv) and chains.needs_history(store, conv, s['Address'])
                        # the screenshot IS the ask in a "see below" mail, so it is fetched BEFORE
                        # triage and handed to it - then saved once the message row exists.
                        # ...but only for mail we do not already have. The overlap window is re-read on
                        # purpose and ingest_message drops a repeat on its first line - with this fetch
                        # sitting ABOVE that line, every re-read mail pulled its attachments over the wire
                        # again to discard them: 32.7 MB of P&L spreadsheets on one startup, base64'd to
                        # ~43 MB, which WAS the catch-up (the owner's mailbox, 2026-09-17). message_exists
                        # is the same indexed question ingest asks, and costs nothing to ask here first.
                        atts = []
                        if wants_attachments(m) and not store.message_exists(f"graph:{m['id']}"):
                            try: atts = mail_attachments(tok, s['Address'], m['id'])
                            except Exception as e:
                                # ...a miss Graph may yet answer (a throttle, its own trouble, a token that lapsed mid-poll, a dropped
                                # line) holds this mail for the next poll: let in without its files, it never asked for them again
                                if _http_status(e) not in (400, 403, 404): raise
                                logger.warning(f"attachments for {m['id']} failed: {e}")
                        # an invite is read in full once, as it arrives: the meeting to answer and whether it still needs answering
                        inv = is_invite(m)
                        cal_ = None
                        if inv and not store.message_exists(f"graph:{m['id']}"):
                            from . import calwrite
                            cal_ = calwrite.graph_invite(store, tok, s['Address'], m)
                        out = arrive(store, file_only=file_only, atts=atts, msg={
                            'external_id': f"graph:{m['id']}", 'channel': 'email',
                            'subject': m.get('subject'), 'body': _body(m), 'own_text': _own(m),
                            'from_name': frm.get('name'), 'from_email': frm.get('address'),
                            'to': _addrs(m.get('toRecipients')), 'cc': _addrs(m.get('ccRecipients')),
                            'conversation_id': m.get('conversationId'), 'sent_at': _local(m.get('receivedDateTime') or ''),
                            'source_link': m.get('webLink'), 'source_name': s['Address'],
                            'invite': inv, **({'cal': cal_} if cal_ else {}),
                            **_header_marks(m),
                            'mail_meta': {'folder': folder, 'focus': m.get('inferenceClassification'),
                                          'preview_only': not bool((m.get('body') or {}).get('content')),
                                          **({'reply_to': rt} if (rt := _addrs(m.get('replyTo'))) else {}),
                                          'flag': (m.get('flag') or {}).get('flagStatus'),
                                          'invite': inv, **({'cal': cal_} if cal_ else {}), **att_marks(atts), **_mail_ids(m),
                                          **links_meta((m.get('body') or {}).get('content'))}}, llm=llm)
                        # a duplicate is still mail the hub has read - the flag may just be
                        # older than the switch, and skipping it would strand those bold rows
                        if read_it and not m.get('isRead') and out['status'] != 'history':
                            try: mark_mail_read(tok, s['Address'], m['id'])
                            except Exception as e: logger.warning(f"marking mail {m['id']} read failed: {e}")
                        # ...but only for mail that STAYED. A skip policy's mail is never shown, so the
                        # chain behind it is never read either - and a shared log mailbox is one dead
                        # conversation per message: a 3-day catch-up bought 634 history calls that each
                        # listed the one message we already had and added nothing (3.5 of its 13 minutes).
                        if fresh_thread and out['status'] not in ('skipped', 'ignored', 'duplicate'):
                            # Another configured folder may still own older messages in this
                            # conversation. History must wait for every intake folder to finish.
                            before = _local(m.get('receivedDateTime') or '')
                            history_pending[conv] = max(history_pending.get(conv, ''), before)
                        return int(out['status'] != 'duplicate')
                    return take
                # your replies ride along as CONTEXT: attached to the thread's task, visible on the
                # timeline, never triaged into work - then every folder the source asks for (the Inbox
                # alone unless the card says otherwise), each oldest first and read to the end
                folders = [('sentitems', lambda m: ingest_outbound_mail(store, s['Address'], m))] + [(f, inbound(f)) for f in source_folders(s)]
                # your own replies are always read in full; inbound mail pays for its body only if a
                # bodyless rule has not already thrown it away (policy.dropped_unseen)
                from . import policy as policy_engine
                pols = store.list_policies()
                sent_fill = _hydrate(tok, s['Address'])
                in_fill = _hydrate(tok, s['Address'], drop=lambda m: policy_engine.dropped_unseen({**_envelope(m), 'source_name': s['Address']}, pols))
                broken = []
                for folder, handle in folders:
                    try:
                        n += _mail_folder(tok, s, folder, cycle_since, through, cursor, handle, save,
                                          hydrate=sent_fill if folder == 'sentitems' else in_fill)
                    except _MailSourceChanged as e:
                        logger.warning(f"outlook {s['Address']} {folder}: {e}")
                        broken.append(f'{folder}: {e}')
                        break                           # disabled/retargeted source: make no more provider calls
                    except Exception as e:
                        logger.warning(f"outlook {s['Address']} {folder}: {e}")
                        # ...a folder the card chose that is not there any more (deleted in Outlook: 404 on every poll) has nothing left
                        # to wait for - held as unfinished, it froze the cycle's cutoff, and mail into the Inbox after it was never read
                        if folder not in ('inbox', 'sentitems') and _http_status(e) == 404: errors.append(GONE_FOLDER); continue
                        broken.append(f'{folder}: {e}')
                if broken:
                    errors += broken; continue     # the watermark waits for the folders that did not finish
                if not store.patch_source_poll_state(
                        s['SourceId'], config_remove=('mail_cursor', 'mail_cursor_skip',
                                                      'mail_cursor_marker', 'mail_cursor_basis'),
                        last_polled_at=_local(through), expect_fields=expect_fields,
                        expect_config=expect_config):
                    errors.append(f"{s['Address']}: source changed while Outlook catch-up was finishing")
                else:
                    # Only a completed, still-owned intake cycle may fetch missing history.
                    # Replay duplicates participate when completed folders are read again after
                    # another folder failed; their arrivals have already landed.
                    from . import chains
                    for conv, before in history_pending.items():
                        try: chains.refresh_outlook(store, tok, s['Address'], conv, before=before)
                        except Exception as e: logger.warning(f'chain history for {conv} skipped: {e}')
                continue                            # exact cutoff above replaces generic touch_source(now)
            elif c['Type'] == 'teams':
                # the source's read state: a rewound (or never read) source starts from its window, never from an old delta link
                kept = _cfg(s).get('teams_state') or {}
                state = kept if s.get('LastPolledAt') else {'seen': kept.get('seen') or {}}
                n += ingest_teams_chats(store, s['Address'], tok, since, llm, file_only, read_it, user=user, state=state)
                if late := teams_late(store, tok, s['Address'], state, user):
                    n += ingest_teams_chats(store, s['Address'], tok, since, llm, file_only, read_it, user=user, state=state, feed=late)
                store.patch_source_poll_state(s['SourceId'], config_set={'teams_state': state})
                if (behind := behind_line(store, late)): errors.append(behind)
            elif c['Type'] == 'github':
                from .store import roles_of
                if s.get('ConnectorId') != c['ConnectorId']: continue
                roles = roles_of(c)
                # a repo with BOTH kinds off was not read, so its watermark must not
                # move: advancing it would step over the issues sitting there, and
                # switching the repo on later would only ever see what came next
                if set(gh_modes(s, file_only, roles)) == {'off'}: continue
                # ONE dead repo must not blind the others. A renamed or deleted repo answers 404 for
                # ever, and with no guard of its own that error escaped the whole source loop: every
                # repo listed after it went unpolled, on every cycle, saying nothing. The mail branch
                # above has had this guard for as long as it has had folders that can fail.
                try: n += ingest_github_issues(store, s, tok, since, llm, file_only, roles)
                except Exception as e:
                    errors.append(f"{s['Address']}: {_repo_error(e)}")
                    logger.warning(f"github: {s['Address']} could not be read ({e})")
                    # ...and the watermark stays PUT. Stamping a repo we failed to read would step
                    # over whatever arrived in the window we never saw.
                    continue
            elif c['Type'] in ('gmail', 'imap'):
                # one poll per connector (the UID watermark lives there); its own source only
                from . import imapmail
                if s['ConnectorId'] != c['ConnectorId']: continue
                n += imapmail.poll_imap(store, full, [s], llm, file_only, math.ceil(max(backfill_hours, first) / 24))
            elif c['Type'] in CLOUD:
                # per SOURCE: each discovered object carries its own mode, and 'report'
                # (the default) means the Reports tab may use it but nothing is polled.
                # The picker OUTRANKS the card's role, like github's per-repo pickers:
                # 'tasks' on a tool-only card means tasks, not a filed feed row.
                mode = json.loads(s.get('ConfigJson') or '{}').get('mode') or 'report'
                if mode not in ('feed', 'tasks'): continue
                from .reports import aws_connection, azure_connection
                mod = __import__(f'taskuary.{c["Type"]}', fromlist=['x'])
                conn_cfg = (aws_connection if c['Type'] == 'aws' else azure_connection)(store, c['ConnectorId'])
                # per source, like github's repos: a throttle on page 40 of one bucket must not
                # skip the log groups after it, and the failed bucket keeps its watermark
                try: n += mod.poll_source(store, conn_cfg, s, since, llm, mode == 'feed')
                except Exception as e:
                    logger.warning(f"cloud poll failed ({s['Address']}): {e}"); errors.append(f"{s['Address']}: {e}")
                    continue
            elif c['Type'] == 'discord':
                # per SOURCE, like slack: each watched channel id is its own source
                from . import devtools
                try: n += devtools.poll_discord(store, full, s, since, llm, file_only)
                except Exception as e:
                    logger.warning(f"discord poll failed ({s['Address']}): {e}"); errors.append(f"{s['Address']}: {e}")
                    continue
            elif c['Type'] in CHAT_SERVERS:
                # the same shape as Discord, and for the same reason: one watched room per
                # source, so a rate limit in one room cannot skip the rooms after it
                from . import chatservers
                try: n += chatservers.POLLS[c['Type']](store, full, s, since, llm, file_only)
                except Exception as e:
                    logger.warning(f"{c['Type']} poll failed ({s['Address']}): {e}"); errors.append(f"{s['Address']}: {e}")
                    continue
            elif c['Type'] == 'slack':
                # paged like mail: one page of 25 and a watermark at 'now' lost the rest (audit 2026-09-02)
                # per channel, like the others: one the bot was removed from (not_in_channel) must not skip the rest
                hist_all, cursor = [], None
                try:
                    while len(hist_all) < 500:
                        hist = _slack(tok, 'conversations.history', channel=s['Address'], oldest=since.timestamp(),
                                      limit=100, **({'cursor': cursor} if cursor else {}))
                        hist_all += hist.get('messages', [])
                        cursor = (hist.get('response_metadata') or {}).get('next_cursor')
                        if not cursor: break
                except Exception as e:
                    logger.warning(f"slack poll failed ({s['Address']}): {e}"); errors.append(f"{s['Address']}: {e}")
                    continue
                msgs = [m for m in reversed(hist_all) if slack_said(m)]
                # the channel's read cursor is ONE timestamp - the newest line we took
                if read_it and msgs: mark_slack_read(tok, s['Address'], msgs[-1].get('ts'))
                own = slack_own_team(store, full, tok)
                names = {t: slack_team_name(tok, t) for t in {str(m.get('user_team') or m.get('team') or '') for m in msgs} - {'', own}}
                for m in msgs:
                    msg = slack_msg(s, m, own, names)
                    # files fetched once: a line read again (an edit is judged by ingest) does not download them again
                    atts, missed = slack_files(tok, m) if m.get('files') and not store.message_exists(msg['external_id']) else ([], [])
                    from .messengers import NO_WORDS, unread_note
                    msg['body'] = '\n\n'.join(x for x in (msg['body'], unread_note(missed, 'Slack')) if x) or (NO_WORDS if atts else '')
                    out = arrive(store, msg, atts, llm=llm, file_only=file_only)
                    n += out['status'] != 'duplicate'
            store.touch_source(s['SourceId'])
        store.touch_connector(c['ConnectorId'], '; '.join(errors) if errors else None)
        _watch(store, full, '; '.join(errors) if errors else None)
    except Exception as e:
        from .messengers import BridgeDown
        if isinstance(e, BridgeDown):               # logged when it goes down and when it is back, never every poll
            from . import wabridge
            e = wabridge.supervise(store, full, str(e))
        else: logger.warning(f"channel poll failed ({c['Type']}): {e}")
        store.touch_connector(c['ConnectorId'], str(e))
        _watch(store, full, str(e))
    return n


def _watch(store, c, err):
    """Signed out of Microsoft, and back: problems.py keeps the story (when it lapsed, what came in since)."""
    from . import problems
    try: problems.watch_mail(store, c, err)
    except Exception as e: logger.warning(f'could not note the mail sign-in state: {e}')


def poll_channels(store, backfill_hours: float = 0, progress=None, only=None) -> int:
    """Ingest new items for every connection the owner marked as a TRIGGER, through the
    same triage funnel (incl. the configured AI, if any). A connection without the trigger
    role is still usable by agents and reports - it just never creates work on its own.
    Failures land on the card. `backfill_hours` reaches further back than the watermark - see
    _since; it is how startup catches up on mail that arrived while the app was closed.

    Independent HTTP waits overlap. SQLite writes hop onto one writer thread. Drain of
    the same conversation stays sequential - that is a later pass, not this one."""
    # THE DEMO NEVER POLLS (server.lifespan says so; opening a chat task's row still refreshed its channel): its cards are props, and a read of
    # one failed onto the card as "last test failed" - or reached whatever bridge listened on this computer
    from . import demo
    if demo.enabled(): return 0
    from .llm import build_llm
    from .ingest import _deferring
    # ...and no brain at all for a DEFERRED poll - the chat doorway's once-a-second read (server._poll_quick): what it reads is stored
    # for the drain, which builds its own brain to judge it, so the one built here every second was never called (2026-11-06)
    try: llm = None if _deferring() else build_llm(store, job='triage')
    except Exception: llm = None
    # a mailbox card whose source row was never created polls nothing at all, and looks connected
    # the whole time it is doing so - so it heals itself here, before the source list is read
    for c in store.list_connectors():
        if c['Type'] in ('imap', 'gmail') and c['Active']:
            try:
                from . import imapmail
                imapmail.ensure_source(store, store.get_connector(c['ConnectorId']))
            except Exception as e:
                logger.debug(f"imap: could not heal the source row for {c.get('Name')} - {e}")
    meetings.forget_off(store, store.list_connectors())
    jobs = _poll_jobs(store, only)
    if not jobs: return 0

    def _say(kind, so_far, st):
        if not progress: return
        try:
            st.do(lambda: progress(kind, so_far)) if hasattr(st, 'do') and threading.get_ident() != st.ident else progress(kind, so_far)
        except Exception:
            pass

    tally = _Tally()
    if len(jobs) == 1:
        c, file_only = jobs[0]
        _say(c['Type'], 0, store)
        with _card_read(store, c, backfill_hours), tally.on(lambda n: _say(c['Type'], n, store)):
            n = _poll_one(store, c, file_only, backfill_hours, llm)
        _say(c['Type'], tally.n, store)           # the whole count, never one the once-a-second say left behind
        return _file_after(store, n)

    # said as it happens, not at the end: the timeline is refreshing while this runs, so
    # "reading Outlook" beside rows that are already arriving beats a spinner and a wait
    writer = _Writer(store)
    try:
        def run(c, file_only):
            from . import ingest as ingest_mod
            _say(c['Type'], tally.n, writer)
            # inherit the poll thread's deferred(): our threading.local is off, and without
            # this wrap we would triage in parallel - the thing drain exists to prevent
            with ingest_mod.deferred() if ingest_mod._parent_deferring() else contextlib.nullcontext(),                  _card_read(writer, c, backfill_hours), tally.on(lambda n: _say(c['Type'], n, writer)):
                return _poll_one(writer, c, file_only, backfill_hours, llm)
        with ThreadPoolExecutor(max_workers=min(8, len(jobs)), thread_name_prefix='poll') as pool:
            futs = [pool.submit(run, c, fo) for c, fo in jobs]
            n = 0
            for f in futs:
                try: n += f.result()
                except Exception as e: logger.warning(f'channel poll worker failed: {e}')
            _say(jobs[-1][0]['Type'], tally.n, writer)
            return _file_after(store, n)
    finally:
        writer.close()


class _Tally:
    """What one poll has brought in so far, counted where ingest takes a message in (ingest.LANDING) and said at most once a
    second: the sync line's "bringing in 37…" (the owner, 2026-11-10: "next to the word sync show brin[g]ing in emails count").
    It counted a connector only once it had FINISHED, so a first read of three days sat on "reading outlook" with no number."""
    def __init__(self): self.n, self.lock, self.at = 0, threading.Lock(), 0.0

    @contextlib.contextmanager
    def on(self, say):
        from .ingest import LANDING
        def count(msg=None):
            mine = LANDING_HERE.get()
            if mine is not None:                       # ...and the one card's own, for its line (_card_read): how many, in which chats
                mine['n'] += 1
                if (conv := (msg or {}).get('conversation_id') or (msg or {}).get('from_email')) and len(mine['convs']) < CONVS_KEPT: mine['convs'].add(str(conv))
            with self.lock:
                self.n += 1
                n, due = self.n, time.monotonic() - self.at >= 1
                if due: self.at = time.monotonic()
            if due: say(n)
        tok = LANDING.set(count)
        try: yield
        finally: LANDING.reset(tok)


LANDING_HERE = contextvars.ContextVar('landing_here', default=None)
CONVS_KEPT = 500          # the chats one read is told apart by - enough for any sync a person reads a line about


@contextlib.contextmanager
def _card_read(store, c, backfill_hours):
    """What a read of card `c` brought in, kept on its own config: `last_read` {n, chats, since, hours, at, convs} for every read
    that brought something (the owner, 2026-11-20: Sync now "doesn't show what it syncs, how far back, how many messages") - read
    back as its card's line by read_line - and `first_read` {hours, n, at} once its first read moved the watermark (2026-11-10:
    "it says connected but it's not going back"). A first read that failed half-way is still a first read, and says nothing yet."""
    first, since = reads_back(store, c), c.get('LastSyncAt') or ''
    got, start = {'n': 0, 'convs': set()}, datetime.now().isoformat(sep=' ', timespec='seconds')
    # ...the moment it was first tried stands until a read is through: a mail that came while a first read kept failing is new work, not history
    from .ingest import BEFORE
    key = f"first_read_from:{c['ConnectorId']}"
    before = (store.get_setting(key) or start) if first else ''
    if first and before == start: store.set_setting(key, start, 'system')
    tok, old = LANDING_HERE.set(got), BEFORE.set(before)
    try: yield
    finally: LANDING_HERE.reset(tok); BEFORE.reset(old)
    hours, done = max(first_read_hours(store, c), backfill_hours) if first else backfill_hours, first and not reads_back(store, c)
    if done: store.set_setting(key, '', 'system')
    patch = {**({'first_read': {'hours': hours, 'n': got['n'], 'at': start}} if done else {}),
             **({'last_read': {'n': got['n'], 'chats': len(got['convs']), 'since': '' if first else since, 'hours': hours, 'at': start,
                               'convs': sorted(got['convs'])}} if got['n'] else {})}
    if patch:
        try: store.merge_connector_config(c['ConnectorId'], patch)
        except Exception as e: logger.warning(f"could not keep {c['Type']}'s read on its card: {e}")


def read_line(store, c) -> dict | None:
    """The card's last read, said from its own counts: {n, chats, since, hours, at, tasks} - `tasks` the tasks made since that read
    began from the chats it brought in, counted now, so the line grows as triage files them."""
    try: r = json.loads(c.get('ConfigJson') or '{}').get('last_read')
    except ValueError: r = None
    if not r: return None
    convs = r.get('convs') or []
    tasks = store._rows(f"SELECT COUNT(DISTINCT t.TaskId) AS n FROM task t JOIN message m ON m.TaskId = t.TaskId WHERE t.CreatedAt >= ? "
                        f"AND (m.ConversationId IN ({','.join('?' * len(convs))}) OR m.FromEmail IN ({','.join('?' * len(convs))}))",
                        (r.get('at') or '', *convs, *convs))[0]['n'] if convs else 0
    return {k: r.get(k) for k in ('n', 'chats', 'since', 'hours', 'at')} | {'tasks': tasks}


def _file_after(store, n: int) -> int:
    """After the mail is in, handled mail goes to Archive when the owner chose that (filing.py). Never costs the poll."""
    try:
        from . import filing
        filing.file_handled(store)
    except Exception as e: logger.warning(f'filing handled mail failed: {e}')
    return n


def _http_status(e):
    "An error's HTTP status, as say reads it (say._status) - the one reading."
    from .say import _status
    return _status(e)
