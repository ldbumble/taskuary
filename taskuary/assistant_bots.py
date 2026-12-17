"""Private, owner-only Socket Mode transports for the existing phone assistant.

The workplace inbox cards never enter this path. Only the owner's own direct
message can establish a return address. No public webhook or inbound port.
"""
import hashlib
import json
import re
import secrets
import threading
import time
from urllib.parse import quote, urlsplit

import requests

from . import spawn

KINDS = ('slack_bot', 'teams_bot')
GEOS = ('amer', 'emea', 'apac')
_GUID = r'[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}'
_lock = threading.RLock()
_workers = {}
_tokens = {}


def config(c):
    return json.loads(c.get('ConfigJson') or '{}')


def identity(c):
    """An old handoff, retry or button cannot follow a changed account."""
    cfg = config(c)
    ids = ('workspace_id', 'owner_id') if c['Type'] == 'slack_bot' else ('tenant_id', 'client_id', 'owner_id')
    parts = [str(cfg.get(k) or '').strip() for k in ids]
    if c['Type'] == 'slack_bot':
        if not re.fullmatch('T[A-Z0-9]+', parts[0]) or not re.fullmatch('[UW][A-Z0-9]+', parts[1]):
            raise ValueError('Enter your Slack workspace ID (T…) and personal member ID (U… or W…).')
    elif c['Type'] != 'teams_bot' or not all(re.fullmatch(_GUID, x) for x in parts):
        raise ValueError('Enter the tenant ID, application ID and your own Entra user object ID as GUIDs.')
    return hashlib.sha256(json.dumps([c['Type'], c['ConnectorId'], *parts]).encode()).hexdigest()[:32]


def paired(c):
    try:
        chat = identity(c)
        return chat if config(c).get('assistant_chat') == chat else ''
    except (TypeError, ValueError, KeyError):
        return ''


def route(store, chat):
    return json.loads(store.get_setting('bot_dm:' + chat) or '{}') if chat else {}


def _request(url, token='', **kw):
    headers = {'Authorization': 'Bearer ' + token} if token else {}
    try:
        r = requests.post(url, headers=headers, timeout=12, allow_redirects=False, **kw)
        if 200 <= r.status_code < 300:
            return r.json() if r.content else {}
    except (requests.RequestException, ValueError):
        raise RuntimeError('Bot connection failed. Check the network and try again.') from None
    raise RuntimeError(f'Bot service returned HTTP {r.status_code}. Check the app credentials, tenant and Socket Mode.')


def _slack(token, method, **kw):
    result = _request('https://slack.com/api/' + method, token, json=kw)
    if not result.get('ok'):
        error = result.get('error')
        if error not in ('invalid_auth', 'token_revoked', 'missing_scope', 'not_authed', 'channel_not_found',
                         'not_allowed_token_type', 'invalid_blocks', 'ratelimited'): error = 'request rejected'
        raise RuntimeError(f'Slack {method} failed ({error}). Check both tokens, scopes and Socket Mode.')
    return result


def _teams_token(c):
    cfg = config(c)
    key = identity(c), hashlib.sha256(c['Secret'].encode()).digest()
    with _lock:
        token, until = _tokens.get(key, ('', 0))
        if until > time.monotonic(): return token
    data = _request(f"https://login.microsoftonline.com/{cfg['tenant_id'].strip()}/oauth2/v2.0/token",
                    data={'grant_type': 'client_credentials', 'client_id': cfg['client_id'].strip(),
                          'client_secret': c['Secret'], 'scope': 'https://api.botframework.com/.default'})
    token = data['access_token']
    with _lock:
        if len(_tokens) >= 8: _tokens.clear()
        _tokens[key] = token, time.monotonic() + int(data.get('expires_in', 3600)) - 90
    return token


def _session(c, geo):
    identity(c)
    cfg = config(c)
    if not c.get('Secret'): raise ValueError('Enter the bot credential on this card.')
    if c['Type'] == 'slack_bot':
        if not cfg.get('app_token', '').startswith('xapp-') or not c['Secret'].startswith('xoxb-'):
            raise ValueError('Provide the xapp- and xoxb- tokens from the same Slack app.')
        auth = _slack(c['Secret'], 'auth.test')
        if auth.get('team_id') != cfg['workspace_id'].strip() or auth.get('user_id') == cfg['owner_id'].strip():
            raise ValueError('Check your Slack workspace and your personal member ID, distinct from the bot ID.')
        url = _slack(cfg['app_token'], 'apps.connections.open')['url']
        if not url.startswith('wss://') or not (urlsplit(url).hostname or '').endswith('.slack.com'):
            raise ValueError('Unexpected Slack socket address.')
        return url, {}
    data = _request(f'https://{geo}.botapi.skype.com/v3/websockets/connect', _teams_token(c))
    url = data['url']
    if data.get('protocolVersion') != 1 or not url.startswith('https://') or not (urlsplit(url).hostname or '').endswith('.service.signalr.net'):
        raise ValueError('Unexpected Teams socket response.')
    return 'wss://' + url[8:], {'Authorization': 'Bearer ' + data['accessToken']}


def test_connection(c):
    _session(c, 'amer')
    return 'Socket credentials accepted. Switch on, then send the bot a private message from your account to finish pairing.'


def _service(url):
    # Never put the app bearer on an arbitrary activity URL.
    u = urlsplit(url)
    if u.scheme != 'https' or u.netloc != 'smba.trafficmanager.net' or u.query or u.fragment or not re.fullmatch(r'/[a-zA-Z0-9/_-]*', u.path):
        raise ValueError('Unexpected Teams service address.')
    return url.rstrip('/')


def _private(c, event):
    """Return a verified DM, message ID, text and opaque button value, or ignore it."""
    cfg = config(c)
    owner = cfg['owner_id'].strip()
    if c['Type'] == 'slack_bot':
        if event.get('type') == 'slash_commands':
            x = event['payload']
            if (x.get('command') != '/taskuary' or x.get('team_id') != cfg['workspace_id'].strip()
                    or x.get('user_id') != owner or not x['channel_id'].startswith('D')): return
            return {'id': x['channel_id']}, x['trigger_id'], '/' + (x.get('text', '').strip() or 'menu'), ''
        if event.get('type') == 'interactive':
            x = event['payload']
            if x.get('type') != 'block_actions' or x['team']['id'] != cfg['workspace_id'].strip() or x['user']['id'] != owner: return
            chat = x['channel']['id']
            if not chat.startswith('D') or len(x['actions']) != 1: return
            action = x['actions'][0]
            if action.get('action_id') != 'taskuary_pick': return
            return {'id': chat}, action['action_ts'], '', action['value']
        if event.get('type') != 'events_api': return
        x = event['payload']
        if x.get('team_id') != cfg['workspace_id'].strip(): return
        m = x['event']
        if (m.get('type') != 'message' or m.get('channel_type') != 'im' or not m['channel'].startswith('D')
                or m.get('user') != owner or m.get('bot_id') or m.get('subtype') not in (None, 'file_share') or m.get('hidden')): return
        return {'id': m['channel']}, x['event_id'], m.get('text', ''), ''
    if event.get('protocolVersion') != 1 or event.get('botKey', '').lower() != cfg['client_id'].strip().lower(): return
    m = event['payload']
    conv = m.get('conversation') or {}
    tenant = cfg['tenant_id'].strip().lower()
    if (m.get('channelId') != 'msteams' or m.get('type') != 'message' or conv.get('conversationType') != 'personal'
            or conv.get('isGroup') or m['from'].get('aadObjectId', '').lower() != owner.lower()
            or (m.get('channelData', {}).get('tenant') or {}).get('id', '').lower() != tenant
            or conv.get('tenantId', tenant).lower() != tenant or not conv.get('id')): return
    dest = {'id': conv['id'], 'service': _service(m['serviceUrl'])}
    return dest, m['id'], m.get('text', ''), (m.get('value') or {}).get('taskuary_pick', '')


TEXT_ONLY = 'Only typed words reach Taskuary here - files, pictures and voice notes go on the desktop.'


def receive(store, c, event):
    from . import remote_assistant as ra
    verified = _private(c, event)
    if not verified: return False
    dest, mid, text, button = verified
    if not mid: return False
    kind, cid, chat = c['Type'], c['ConnectorId'], identity(c)
    with _lock:
        live = store.get_connector(cid, with_secret=True)
        if not live or not live.get('Active') or _signature(live) != _signature(c) or ra.listens(store, live) == 'off': return False
        previous = route(store, chat)
        if (button or event.get('type') == 'slash_commands') and (not paired(live) or previous != dest): return False
        # ...his own verified DM is the route, a re-created bot app's new DM included; only a tap or a command must come from the paired one
        if dest != previous: store.set_setting('bot_dm:' + chat, json.dumps(dest), 'assistant')
        first = not paired(live)
        if first:
            store.merge_connector_config(cid, {'assistant_chat': chat})
            live = store.get_connector(cid, with_secret=True)
        if not ra.enabled(store, kind, chat, live): return bool(first and ra.hello_chat(store, kind, chat))
        if not (button or (text or '').strip()):
            sender(kind)(store, chat, TEXT_ONLY, cid)
            return True
        if button:
            key = 'bot_buttons:' + chat
            choices = json.loads(store.get_setting(key) or '{}')
            text = choices.get(button)
            offered = json.loads(store.get_setting(f'{ra.OFFERED_KEY}:{kind}:{chat}') or '[]')
            if not text or text not in offered: return False
            store.set_setting(key, '{}', 'assistant')
        return ra.intercept(store, kind, chat, text, from_me=True, connector=live,
                            message_id=f'{chat}:{mid}', poll=bool(button))


def sender(kind):
    def send(store, chat, body, connector_id=None, buttons=None):
        from . import remote_assistant as ra
        c = ra.connector_for_chat(store, kind, chat)
        dest = route(store, chat)
        if (not c or not chat or not dest or (connector_id and c['ConnectorId'] != connector_id)
                or ra.listens(store, c) == 'off'):
            raise RuntimeError('Reconnect your private assistant chat.')
        choices = {secrets.token_urlsafe(16): w for w in buttons or []}
        if kind == 'slack_bot':
            body = re.sub(r'(?<!\S)/(menu|next|pause|resume|back|more|refresh)\b', r'/taskuary \1', body)
            blocks = [{'type': 'section', 'text': {'type': 'plain_text', 'text': body[i:i+2900]}}
                      for i in range(0, len(body), 2900)]
            for key, label in choices.items():
                blocks.append({'type': 'actions', 'elements': [{'type': 'button', 'action_id': 'taskuary_pick',
                               'value': key, 'text': {'type': 'plain_text', 'text': label[:75]}}]})
            _slack(c['Secret'], 'chat.postMessage', channel=dest['id'], text=body, blocks=blocks, mrkdwn=False,
                   unfurl_links=False, unfurl_media=False)
        else:
            url = _service(dest['service']) + '/v3/conversations/' + quote(dest['id'], safe='') + '/activities'
            msg = {'type': 'message', 'text': body, 'textFormat': 'plain'}
            if choices:
                card = {'type': 'AdaptiveCard', 'version': '1.2', 'body': [{'type': 'ActionSet', 'actions': [
                    {'type': 'Action.Submit', 'title': label, 'data': {'taskuary_pick': key}}]}
                    for key, label in choices.items()]}
                msg['attachments'] = [{'contentType': 'application/vnd.microsoft.card.adaptive', 'content': card}]
            _request(url, _teams_token(c), json=msg)
        if choices: store.set_setting('bot_buttons:' + chat, json.dumps(choices), 'assistant')
    return send


def _signature(c):
    cfg = config(c)
    return identity(c), c.get('Secret'), cfg.get('app_token')


def _dispatch(store, c, event):
    try:
        receive(store, c, event)
    except (KeyError, TypeError, ValueError, AttributeError):
        # Ignore unknown or malformed event shapes, without logging personal messages.
        return


_RS = '\x1e'


def _frame(store, c, frame):
    """Acknowledge the Socket Mode delivery, not the asynchronous assistant's answer."""
    if c['Type'] == 'slack_bot':
        if frame.get('type') == 'disconnect': raise ConnectionError()
        if frame.get('envelope_id'):
            _dispatch(store, c, frame)
            return {'envelope_id': frame['envelope_id']}
        return
    if frame.get('type') == 7 or frame.get('target') == 'SocketClosing': raise ConnectionError()
    if frame.get('type') != 1 or frame.get('target') != 'Activity': return
    event = frame['arguments'][0]
    _dispatch(store, c, event)
    result = {'protocolVersion': 1, 'envelopeId': event['envelopeId'],
              'status': 501 if event.get('type') == 'invoke' else 200}
    return {'type': 3, 'invocationId': frame['invocationId'], 'result': result}


def _listen(store, c, geo, worker):
    from websockets.sync.client import connect
    url, headers = _session(c, geo)
    teams = c['Type'] == 'teams_bot'
    with connect(url, additional_headers=headers, open_timeout=12, close_timeout=2) as ws:
        if teams: ws.send('{"protocol":"json","version":1}' + _RS)
        last = ping = time.monotonic()
        pending = ''
        while not worker.stop.is_set() and not spawn.closing():
            if teams and time.monotonic() - ping >= 12:
                ws.send('{"type":6}' + _RS)
                ping = time.monotonic()
            if teams and time.monotonic() - last > 45: raise ConnectionError()
            try: raw = ws.recv(timeout=2)
            except TimeoutError: continue
            last = time.monotonic()
            if teams:
                *messages, pending = (pending + raw).split(_RS)
                if len(pending) > 1048576: raise ValueError('Oversize frame')
            else: messages = [raw]
            for message in messages:
                frame = json.loads(message)
                if (teams and frame.get('target') == 'SocketReady') or (not teams and frame.get('type') == 'hello'):
                    worker.state = 'Connected'
                if frame.get('error'): raise ConnectionError()
                if worker.stop.is_set() or spawn.closing(): return
                reply = _frame(store, c, frame)
                if reply: ws.send(json.dumps(reply) + (_RS if teams else ''))


class _Listener(threading.Thread):
    def __init__(self, store, c, geo):
        super().__init__(daemon=True, name=f"taskuary-{c['Type']}-{geo}")
        self.store, self.card, self.geo = store, c, geo
        self.stop = threading.Event()
        self.state = 'Connecting'

    def run(self):
        delay = 2
        while not self.stop.is_set() and not spawn.closing():
            try:
                _listen(self.store, self.card, self.geo, self)
            except Exception as e:
                if self.state == 'Connected': delay = 2
                # Transport exceptions can include single-use credential URLs.
                self.state = 'Reconnecting. Check the bot card and Socket Mode.'
                if isinstance(e, ValueError) or (isinstance(e, RuntimeError) and 'HTTP 40' in str(e)): delay = 60
                self.stop.wait(delay)
                delay = min(60, delay * 2)


def reconcile(store, rows):
    """Called on the existing assistant clock. No network I/O on the clock thread."""
    from . import remote_assistant as ra
    wanted = {}
    for row in rows:
        if row.get('Type') not in KINDS or not row.get('Active'): continue
        c = store.get_connector(row['ConnectorId'], with_secret=True)
        if not c or not c.get('Active') or not c.get('Secret') or ra.listens(store, c) == 'off': continue
        try: _signature(c)
        except (KeyError, TypeError, ValueError): continue
        for geo in GEOS if c['Type'] == 'teams_bot' else ('slack',):
            wanted[id(store), c['ConnectorId'], geo] = c
    with _lock:
        for k, worker in list(_workers.items()):
            if k[0] != id(store): continue
            if k not in wanted or _signature(wanted[k]) != _signature(worker.card) or not worker.is_alive():
                worker.stop.set()
                del _workers[k]
        for k, c in wanted.items():
            if k not in _workers:
                worker = _workers[k] = _Listener(store, c, k[2])
                worker.start()


def status(store, c):
    if c['Type'] not in KINDS: return {}
    with _lock:
        states = [w.state for k, w in _workers.items() if k[:2] == (id(store), c['ConnectorId'])]
    ready = states.count('Connected')
    state = (f'Connected in {ready} of {len(states)} regions' if 0 < ready < len(states) else
             'Connected' if ready else states[0] if states else 'Waiting for connection')
    return {'bot': True, 'socket': state}
