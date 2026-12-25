"""Sign in with Microsoft - Graph for a regular user, through the company's OWN app registration.

The Outlook card used to need an app registration with a client secret and admin-consented APPLICATION permissions - a
tenant owner's road. This is the other one, the one Thunderbird / Apple Mail / rclone take: a PUBLIC client (no secret)
that the person signs in to in the system browser - the OAuth authorization-code flow with PKCE, coming back to this
server on a loopback redirect (REDIRECT_PATH) - their own account, consent to THEIR OWN mailbox. We keep the refresh token
as the card's secret and mint access tokens from it silently from then on.

THE APP IS THE PERSON'S OWN (the owner, 2026-11-05: "i want companies to be able to access their own taskuary and connect
themselves. they can create their own app"; 2026-11-09: the same for a regular Outlook.com / Hotmail person). Taskuary ships no
Microsoft app id: a company's IT registers one in its own Entra ID (single tenant), a person with a personal Microsoft account
registers one in the free directory an Azure free account gives them (Microsoft stopped registering apps outside a directory in
June 2024), open to "Any Entra ID Tenant + Personal Microsoft accounts". Either way: "Mobile and desktop applications" redirect
http://localhost/api/ms/callback, public client flows on, the delegated scopes below; the card carries its client_id and - for a
single-tenant company app only - its tenant_id. A blank tenant is /common; an app open to personal accounts ONLY refuses /common
(AADSTS9002331), so that refusal moves the card to /consumers by itself (personal_door) - no account-type choice on the card.
A self-hoster may set one app for the whole install with TASKUARY_MS_CLIENT_ID. Nothing set: the card shows the steps (NO_APP).

DEVICE CODE IS THE FALLBACK, never the default (an enterprise IT, 2026-10-27: Conditional Access blocks the device-code
flow as a known phishing vector). It stays for a Taskuary the browser cannot reach on localhost - another machine, a
headless box - and only when the owner picks "Sign in with a code instead" on the card.

Graph accepts /users/{upn} with a delegated token for the signed-in user's own mailbox, so
the pollers, sender and calendar reader do not change - they get a token from graph_token
as before, and graph_token asks here when the card says auth=user.

Caveats the card states: a tenant that forbids user consent ends the sign-in at "Need admin
approval" - the admin approves ONCE for everyone (Grant admin consent on the app, or the card's approval link).
Teams chat reading (getAllMessages) is app-only in Graph, so the Outlook sign-in covers mail, send and calendar (reading
it, and answering invites - Calendars.ReadWrite). A TEAMS card signs in the same way with chat scopes of its own
(TEAMS_SCOPES): its chats are read one by one (channels._teams_user_delta) and a reply is posted as the person.
"""
import base64, hashlib, os, re, secrets, time, threading
from urllib.parse import quote, urlencode
import requests
from loguru import logger

AUTH = 'https://login.microsoftonline.com'
GRAPH = 'https://graph.microsoft.com/v1.0'
# Calendars.ReadWrite answers invites and books meetings (calwrite.py) - and reads, so it replaces Calendars.Read. A sign-in
# from before it was asked for holds Calendars.Read only: its refresh asks for exactly what it was granted (refresh_scope),
# so it keeps reading as it always did, and the next sign-in asks for the rest.
# PEOPLE SEARCH (the owner, 2026-10-27: "ask for contacts for Outlook whenever we can"): People.Read is /me/people - the people the
# account writes with, outside contacts and their companies included - and Contacts.Read its own address book (/me/contacts). Both are
# a user's own consent, no admin. A sign-in from before them refreshes with what it was granted (refresh_scope) and the people search
# skips what it cannot read; the card says a fresh sign-in would add them (peoplesearch.missing).
# OPTIONAL, NOT BASE: a tenant whose admin consented to the base scopes alone, with user consent switched off, refuses a sign-in that
# asks for one scope more (AADSTS65001 / AADSTS90094) - its people could not sign in at all. So the people scopes ride along, and a
# refusal of them signs in again with the base scopes only (server._ms_retry_base); the card remembers it (people_refused).
PEOPLE_SCOPES = {'outlook': ('People.Read', 'Contacts.Read'), 'teams': ('People.Read',)}
BASE_SCOPES = 'offline_access User.Read Mail.ReadWrite Mail.Send Calendars.ReadWrite'
SCOPES = f"{BASE_SCOPES} {' '.join(PEOPLE_SCOPES['outlook'])}"
LEGACY_SCOPES = 'offline_access User.Read Mail.ReadWrite Mail.Send Calendars.Read'
# a Teams card's own sign-in: its chats, their senders' names, marking a chat read, and answering in it - none needs an admin.
# TEAMS_CHAT is what an Outlook sign-in is asked for when a Teams card reads through it (channels.graph_creds): never widened, or every
# Outlook sign-in from before a new scope would be refused it and its chats read as lapsed. User.ReadBasic.All already finds the
# organisation's people (/users?$search); People.Read adds the ones this account writes with.
TEAMS_CHAT = 'offline_access User.Read User.ReadBasic.All Chat.ReadWrite ChatMessage.Send'
TEAMS_SCOPES = f"{TEAMS_CHAT} {' '.join(PEOPLE_SCOPES['teams'])}"
PLANNER = 'offline_access User.Read Tasks.Read'      # a Planner card reading through the Outlook sign-in (inboxes.py)
# ALLOW SAVING FILES (the owner, 2026-10-23): a card that opts in signs in again asking for Files.ReadWrite as well - its own OneDrive,
# where Share puts a result (sharing.onedrive). Off by default: the scopes above are never widened unless the card says so.
FILES_SCOPE = 'Files.ReadWrite'
def scopes_for(kind, files: bool = False, people: bool = True) -> str:
    "What a sign-in asks for. people=False: the base scopes alone - what an admin consented to before the people search existed."
    base = (TEAMS_SCOPES if people else TEAMS_CHAT) if kind == 'teams' else (SCOPES if people else BASE_SCOPES)
    return base + (f' {FILES_SCOPE}' if files else '')
_OPTIONAL = {s.lower() for v in PEOPLE_SCOPES.values() for s in v}
def has_optional(scope: str) -> bool: return bool({s.lower() for s in (scope or '').split()} & _OPTIONAL)
def granted(cfg, scope: str):
    "Was `scope` granted to this sign-in? None when the card never wrote down what was (a sign-in from before PW-143): ask and see."
    g = str((cfg or {}).get('granted_scope') or '').strip()
    if not g: return None
    return scope.lower() in {s.lower().rpartition('/')[2] for s in g.split()}
def card_of(cfg) -> str: return 'Teams' if (cfg or {}).get('_kind') == 'teams' else 'Outlook'   # whose sign-in this is, said
# NO SHARED DEFAULT: a company signs in through its own registration (the card's client_id and tenant_id); a self-hoster may name
# one for the whole install. A card that signed in before this through the app Taskuary used to ship keeps its token, but its
# refresh now asks for the company's own app (NO_APP) - a line on the card, never a crash.
PUBLIC_CLIENT_ID = os.getenv('TASKUARY_MS_CLIENT_ID', '').strip()
NO_APP = ("the {card} card needs your own Microsoft app (your company's, or one you register for free for an Outlook.com account) - "
          "enter its Application (client) ID on the card (the steps are there), then sign in with Microsoft")
GUID = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')
TENANT = re.compile(r'^(common|organizations|consumers|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
                    r'|[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+)$', re.I)

_CACHE, _LOCK = {}, threading.Lock()      # refresh token -> (access, expires_at, current refresh token)
on_rotate = None                          # set by the server: (connector id, new refresh token) -> None


def client_id(cfg: dict) -> str: return (cfg.get('client_id') or PUBLIC_CLIENT_ID or '').strip()
def tenant(cfg: dict) -> str: return (cfg.get('tenant_id') or '').strip() or 'common'   # common = work + personal
def is_user(cfg: dict) -> bool: return (cfg or {}).get('auth') == 'user'


class AdminConsent(RuntimeError):
    """The tenant wants an admin to approve Taskuary before its people may sign in."""


class CompanyPolicy(RuntimeError):
    """The tenant's own rules stop this sign-in (an app only assigned people may use, a Conditional Access policy): no retry with
    fewer scopes helps, but the same admin link is what IT acts on, so the server attaches it like AdminConsent's."""


# THE BROWSER SIGN-IN comes back here. Entra ignores the port of an http://localhost redirect on a public client, so the one
# URI the company registers on its app - http://localhost/api/ms/callback - matches whatever port this install listens on. The admin-approval
# link sends exactly that registered URI, no port (ADMIN_REDIRECT): it is what the registration lists, and the port rule is the
# sign-in's - so after Accept the browser tries port 80, and a Taskuary on another port is simply not there (the approval stands).
REDIRECT_PATH = '/api/ms/callback'
ADMIN_REDIRECT, ADMIN_STATE = f'http://localhost{REDIRECT_PATH}', 'admin-consent'


def admin_consent_url(cfg: dict, scope: str = SCOPES) -> str:
    """The link the user forwards to their Microsoft 365 admin. One click + Accept grants the
    delegated scopes for the whole organisation - a consent grant on the company's own app, the same as
    Grant admin consent on its API permissions page.
    NOT v2.0/adminconsent: that endpoint returns only to a Web-platform reply URL, and Taskuary's one redirect is on the
    "Mobile and desktop" platform, so Microsoft stopped there with AADSTS900971 "No reply address provided" for a customer's
    admin even with the registered URI. The authorize endpoint takes a public client's redirect as it is; prompt=admin_consent
    puts the organisation-wide consent screen in front of the admin. It comes back with a code and ADMIN_STATE, which the
    callback reads as approved and never redeems - the verifier behind its PKCE challenge is thrown away here, so nobody can.
    On the machine Taskuary runs on, /api/ms/callback says Approved (admin_return); anywhere else the page does not load, and
    the approval stands all the same."""
    t = tenant(cfg); t = 'organizations' if t == 'common' else t     # personal accounts have no admin
    return f'{AUTH}/{t}/oauth2/v2.0/authorize?' + urlencode({
        'client_id': _need_client(cfg), 'response_type': 'code', 'redirect_uri': ADMIN_REDIRECT, 'response_mode': 'query', 'scope': scope,
        'state': ADMIN_STATE, 'prompt': 'admin_consent', 'code_challenge': _challenge(secrets.token_urlsafe(48)), 'code_challenge_method': 'S256'})


def admin_return(consented: str = None, error: str = None, desc: str = '', code: str = None) -> tuple:
    """What the admin-approval return says, as (ok, head, line) for a plain page - the admin is not signing in, so never a broken sign-in.
    The authorize link comes back with a code (never redeemed), an approval link from before it with admin_consent=True."""
    if not error and (code or str(consented or '').lower() == 'true'):
        return True, 'Approved', 'Everyone in your organisation can now sign in to Taskuary. You can close this tab.'
    d = f'{error or ""}: {desc or ""}'
    if 'AADSTS90094' in d or 'AADSTS90008' in d or 'administrator' in d.lower() and 'role' in d.lower():
        return False, 'Not approved', ('This account cannot approve apps for the organisation - it takes a Microsoft 365 admin '
                                       '(Global, Cloud Application or Application Administrator). Sign in as one and press Accept.')
    if error == 'access_denied' and not _policy(d) or 'AADSTS65004' in d:
        return False, 'Not approved', 'The approval was cancelled, so nothing changed. Open the link again and press Accept to approve Taskuary.'
    if 'AADSTS900971' in d: return False, 'Not approved', ('Microsoft did not accept where this link returns to - it was made by an older '
                                                           'Taskuary. Get a fresh link from the Outlook or Teams card and open that one.')
    return False, 'Not approved', f'Microsoft did not record the approval: {(desc or error or "no reason given")[:300]}'


def _need_client(cfg):
    cid = client_id(cfg)
    if not cid: raise RuntimeError(NO_APP.format(card=card_of(cfg)))
    return cid


def check_app(client: str, tenant_id: str) -> str:
    "What is wrong with the ids typed on the card, in a line - '' when both read right. Microsoft's own check comes at sign-in."
    if not GUID.match(client or ''): return "the Application (client) ID is the GUID on the app's Overview page in Entra ID, like 1b2c3d4e-0000-0000-0000-000000000000"
    # blank is /common: an app open to personal accounts (Outlook.com, Hotmail) needs none, and Microsoft names a missing one (AADSTS50194)
    if (tenant_id or '').strip() and not TENANT.match(tenant_id.strip()):
        return "the Directory (tenant) ID is the GUID on the same Overview page (or your domain, like northwind.example) - or leave it blank for an Outlook.com account"
    return ''


def redirect_uri(port) -> str: return f'http://localhost:{int(port or 7787)}{REDIRECT_PATH}'
def _challenge(verifier: str) -> str: return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()


def browser_start(cfg: dict, scope: str, redirect: str) -> dict:
    """Begin the authorization-code + PKCE sign-in: the URL the browser opens, and the one-time state and verifier the server keeps.
    The verifier never leaves this process; the URL carries only its S256 hash."""
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    url = f'{AUTH}/{tenant(cfg)}/oauth2/v2.0/authorize?' + urlencode({
        'client_id': _need_client(cfg), 'response_type': 'code', 'redirect_uri': redirect, 'response_mode': 'query', 'scope': scope,
        'state': state, 'code_challenge': _challenge(verifier), 'code_challenge_method': 'S256', 'prompt': 'select_account'})
    return {'url': url, 'state': state, 'verifier': verifier}


def code_redeem(cfg: dict, code: str, verifier: str, redirect: str, scope: str) -> dict:
    """The code the browser brought back, for tokens - with the verifier only this server holds. Raises like device_poll."""
    r = requests.post(f'{AUTH}/{tenant(cfg)}/oauth2/v2.0/token', timeout=20,
                      data={'client_id': _need_client(cfg), 'grant_type': 'authorization_code', 'code': code, 'redirect_uri': redirect,
                            'code_verifier': verifier, 'scope': scope})
    if r.status_code == 200: return _tokens(r.json())
    raise _refusal(_err(r))


def callback_error(error: str, desc: str = '') -> Exception:
    """What Microsoft's redirect said instead of a code, as the exception device_poll would have raised for it."""
    d = f'{error}: {desc}' if desc else error
    if error == 'access_denied' and not (_needs_admin(d) or _policy(d)): return RuntimeError('you declined the sign-in')
    return _refusal(d)


# AN APP FOR PERSONAL ACCOUNTS ONLY answers /common with AADSTS9002331 "use the /consumers endpoint": the card's blank tenant
# meant "whatever the app takes", so that answer IS the inference - the sign-in moves to /consumers and the card keeps it
PERSONAL_ONLY = 'AADSTS9002331'
def personal_door(cfg: dict, desc: str):
    "The card's config moved to /consumers when Microsoft said the app takes personal accounts only and the card asked /common; else None."
    return {**cfg, 'tenant_id': 'consumers'} if PERSONAL_ONLY in (desc or '') and tenant(cfg).lower() == 'common' else None


def device_start(cfg: dict, scope: str = SCOPES) -> dict:
    """Begin the device-code flow: what to show the user (code + URL) and what to poll with. 'tenant' rides along when the
    sign-in had to move to /consumers (personal_door) - the server keeps it on the card."""
    r = requests.post(f'{AUTH}/{tenant(cfg)}/oauth2/v2.0/devicecode', timeout=20,
                      data={'client_id': _need_client(cfg), 'scope': scope})
    if r.status_code != 200:
        moved = personal_door(cfg, _err(r))
        if moved: return {**device_start(moved, scope), 'tenant': 'consumers'}
        raise RuntimeError(f'Microsoft refused to start sign-in ({r.status_code}): {_friendly(_err(r))}')
    j = r.json()
    return {'device_code': j['device_code'], 'user_code': j['user_code'], 'verification_uri': j['verification_uri'],
            'expires_in': int(j.get('expires_in') or 900), 'interval': int(j.get('interval') or 5), 'message': j.get('message', '')}


def device_poll(cfg: dict, device_code: str) -> dict:
    """One poll. {'pending': True} until the user finishes; tokens when they have; raises when
    they declined or the code expired."""
    r = requests.post(f'{AUTH}/{tenant(cfg)}/oauth2/v2.0/token', timeout=20,
                      data={'client_id': _need_client(cfg), 'device_code': device_code,
                            'grant_type': 'urn:ietf:params:oauth:grant-type:device_code'})
    if r.status_code == 200: return _tokens(r.json())
    err = (r.json() if r.headers.get('content-type', '').startswith('application/json') else {}).get('error', '')
    if err in ('authorization_pending', 'slow_down'): return {'pending': True, 'slow': err == 'slow_down'}
    if err == 'expired_token': raise RuntimeError('the code expired before you finished - start the sign-in again')
    if err == 'authorization_declined': raise RuntimeError('you declined the sign-in')
    raise _refusal(_err(r))


def refresh_scope(cfg: dict) -> str:
    """What a refresh asks for: what this sign-in was granted. Asking an older sign-in for Calendars.ReadWrite it never
    consented to is refused (AADSTS65001) - and a refusal reads as the sign-in lapsing, for every read it used to make.
    `_scope`: a Teams card reading through the SAME account's Outlook sign-in asks that sign-in for the chat scopes."""
    if (cfg or {}).get('_scope'): return cfg['_scope']
    granted = [s for s in str((cfg or {}).get('granted_scope') or '').split() if s.lower() not in ('openid', 'profile', 'email')]
    return ' '.join(dict.fromkeys(['offline_access', *granted])) if granted else LEGACY_SCOPES


def refresh(cfg: dict, refresh_token: str) -> dict:
    r = requests.post(f'{AUTH}/{tenant(cfg)}/oauth2/v2.0/token', timeout=20,
                      data={'client_id': _need_client(cfg), 'refresh_token': refresh_token,
                            'grant_type': 'refresh_token', 'scope': refresh_scope(cfg)})
    # only Microsoft REFUSING the token is a lapse: a 5xx or a throttle is their service having a bad minute, and
    # calling it "signed out" would send the owner to sign in again for nothing (problems.py reads LAPSED)
    if r.status_code in (400, 401):
        # ...but an Outlook sign-in never asked for Teams is not lapsed: the Teams card signs in for its chats itself
        if cfg.get('_for') == 'teams' and _needs_admin(_err(r)):
            raise RuntimeError(f"the Outlook sign-in for {cfg.get('account') or 'this account'} was not given Teams access - "
                               'press Sign in with Microsoft on the Teams card')
        if cfg.get('_for') == 'ms_planner' and _needs_admin(_err(r)):     # ...and never Planner access: the Outlook sign-in has NOT lapsed
            raise RuntimeError(f"the Microsoft sign-in for {cfg.get('account') or 'this account'} was not given Planner access - IT adds "
                               "Tasks.Read to your company's Microsoft app, then Sign in with Microsoft again on the Outlook card")
        if cfg.get('_for') == 'meeting' and _needs_admin(_err(r)):        # ...nor the transcripts' own scopes: an admin's to approve, the sign-in is fine
            from .meetings import APPROVE
            raise RuntimeError(f"Meetings: the Microsoft sign-in for {cfg.get('account') or 'this account'} may not read meeting transcripts yet - {APPROVE}")
        raise RuntimeError(f'{LAPSED} - sign in again on the {card_of(cfg)} card ({_friendly(_err(r))})')
    if r.status_code != 200: raise RuntimeError(f'Microsoft did not answer the sign-in check ({r.status_code}) - trying again next time')
    return _tokens(r.json())


LAPSED = 'the Microsoft sign-in has lapsed'


def lapsed(err) -> bool:
    """Is this card's last error Microsoft signing the owner out? The card and the bell both ask."""
    return LAPSED in str(err or '')


def access_token(cfg: dict, refresh_token: str) -> str:
    """A live access token for a signed-in card - cached until a minute before expiry, and a
    rotated refresh token is handed to on_rotate so it survives a restart.

    The mint itself sits inside the lock: Outlook and Teams can share one refresh token,
    and a parallel poll that minted twice would rotate the first token out from under the
    second. Waiters reuse the cache entry the first thread just wrote."""
    if not refresh_token: raise RuntimeError(f'not signed in - click "Sign in with Microsoft" on the {card_of(cfg)} card')
    key = (refresh_token, refresh_scope(cfg))       # one sign-in asked for mail and, by a Teams card, for chats: two tokens
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and hit[1] > time.time() + 60: return hit[0]
        rt_now = hit[2] if hit else refresh_token
        t = refresh(cfg, rt_now)
        new_rt = t.get('refresh_token') or rt_now
        _CACHE[key] = (t['access_token'], time.time() + int(t.get('expires_in') or 3600), new_rt)
    if new_rt != refresh_token and on_rotate and cfg.get('_cid'):
        try: on_rotate(cfg['_cid'], new_rt)
        except Exception as e: logger.warning(f'could not persist the rotated Microsoft refresh token: {e}')
    return t['access_token']


def me(token: str) -> dict:
    """Who signed in - the address the mailbox source is created for."""
    r = requests.get(f'{GRAPH}/me', params={'$select': 'displayName,mail,userPrincipalName'},
                     headers={'Authorization': f'Bearer {token}'}, timeout=20)
    r.raise_for_status()
    j = r.json()
    return {'account': (j.get('mail') or j.get('userPrincipalName') or '').strip(), 'name': j.get('displayName') or ''}


def _tokens(j: dict) -> dict:
    # the scopes Microsoft actually granted ride along: a sign-in without Mail.Send is knowable before a send (PW-143)
    return {'access_token': j['access_token'], 'refresh_token': j.get('refresh_token'),
            'expires_in': j.get('expires_in'), 'scope': j.get('scope')}


def _err(r) -> str:
    try: j = r.json(); return j.get('error_description') or j.get('error') or r.text[:300]
    except ValueError: return r.text[:300]


def _needs_admin(desc: str) -> bool:
    # AADSTS900971 "No reply address provided": what a corporate account sees after "Need admin approval" -> return without consent
    d = desc or ''
    return ('AADSTS65001' in d or 'AADSTS90094' in d or 'AADSTS900971' in d or 'consent_required' in d.lower()
            or ('consent' in d.lower() and 'admin' in d.lower()))


def _policy(desc: str) -> bool:
    "AADSTS50105: the app is limited to people IT assigned; AADSTS53003: a Conditional Access policy blocked the sign-in."
    d = desc or ''
    return 'AADSTS50105' in d or 'AADSTS53003' in d or 'conditional access' in d.lower()


def _refusal(d: str) -> Exception:
    "Microsoft's refusal as the exception the card reads: the admin link rides on the first two, never on a plain error."
    return (AdminConsent if _needs_admin(d) else CompanyPolicy if _policy(d) else RuntimeError)(_friendly(d))


def _friendly(desc: str) -> str:
    """Entra's error prose, said the way the card should say it."""
    d = desc or ''
    if _needs_admin(d):
        return ('your company asked for an admin\'s approval ("Need admin approval") - your IT admin approves Taskuary once with the '
                'approval link below, then sign in again')
    if 'AADSTS50011' in d:            # the redirect the sign-in sent is not one the company's app lists
        sent = re.search(r"redirect URI '([^']+)'", d)
        return ("Microsoft says the redirect URI does not match (AADSTS50011). In your company's app in Entra ID: Authentication → "
                f"Add a platform → Mobile and desktop applications → add {ADMIN_REDIRECT}"
                + (f" (this sign-in sent {sent.group(1)})" if sent and sent.group(1) != ADMIN_REDIRECT else '') + ', then sign in again')
    if 'AADSTS700016' in d or 'AADSTS90002' in d:
        return ("Microsoft finds no such app in that directory (AADSTS700016) - the Application (client) ID or the Directory (tenant) ID "
                "on the card is wrong. Copy the Application (client) ID again from the app's Overview page in Entra ID; for an Outlook.com "
                "account leave the Directory (tenant) ID blank, and check the app's Supported account types include personal Microsoft accounts")
    if 'AADSTS50194' in d:            # a single-tenant app asked through /common
        return ("your app takes accounts from its own directory only (AADSTS50194). A work account: enter the Directory (tenant) ID from "
                "the app's Overview page. An Outlook.com or Hotmail account: register the app again with Supported account types "
                "\"Any Entra ID Tenant + Personal Microsoft accounts\" and put its new Application (client) ID on the card")
    if 'AADSTS50020' in d:            # a personal account signing in to a single-tenant app (or one from another directory)
        return ("this app does not take that kind of account (AADSTS50020). For an Outlook.com or Hotmail account, register the app again "
                "with Supported account types \"Any Entra ID Tenant + Personal Microsoft accounts\", put its new Application (client) ID "
                "on the card and leave the Directory (tenant) ID blank")
    # ...the same app asked through /consumers: AADSTS9002332, or AADSTS70002 "The client does not exist or is not enabled for consumers"
    if 'AADSTS9002332' in d or re.search(r'AADSTS70002\b', d) and 'consumers' in d.lower():
        return ("your app takes work or school accounts only (AADSTS9002332) - clear the Directory (tenant) ID on the card, or, for an "
                "Outlook.com account, register the app again with \"Any Entra ID Tenant + Personal Microsoft accounts\"")
    if PERSONAL_ONLY in d:
        return ("your app takes personal Microsoft accounts only (AADSTS9002331) - leave the card's Directory (tenant) ID blank "
                "(or type consumers) and sign in again")
    if 'AADSTS7000218' in d or re.search(r'AADSTS70002\b', d):   # the redirect is on the Web platform, or public client flows are off
        return ("Microsoft wants a client secret from this app (AADSTS7000218) - in your app's Authentication page, put the redirect "
                "under Mobile and desktop applications (not Web) and set Allow public client flows to Yes, then Save")
    if 'AADSTS50076' in d or 'AADSTS50079' in d: return 'your organisation needs multi-factor sign-in - complete it in the browser and try again'
    if _policy(d):
        return ('your company\'s policy stops this sign-in until your IT admin allows Taskuary - your IT admin approves Taskuary once with the '
                'approval link below (and, if it asks, gives you access to it), then sign in again')
    return d[:300]
