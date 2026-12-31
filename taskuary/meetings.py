"""MEETINGS COME IN LIKE MAIL (the owner, 2026-12-25): a finished meeting is one arrival on the ordinary road - what it was, when, who was
invited, a link back, its notes, and its whole transcript as a FILE on that message (channels.arrive, the road a mail's attachments take).

Every card is two small readers: `found` (the meetings that ended in a window) and `words` (one meeting's notes and transcript, or nothing
yet). `poll` is the one road over them: from the moment the owner switched it on, never history; each meeting once, by the vendor's own id;
one whose words are not there yet is asked again, less often as it ages, for LATE; every refusal is a line on the card with the way on.

It opens ONE task, whose agent does the rest with the tools it has (JOB is all it is told). No extraction here and no side model.

A TRANSCRIPT IS EVERYBODY'S WORDS, not the organiser's: the task starts by itself only where everyone invited is somebody the owner deals
with (senders._room_known); a card that does not say who was there waits for his Trust.

TEAMS reads with a token of its own on the same Microsoft sign-in (SCOPES, asked for only here and only when switched on): what mail and
chats ask for is unchanged, so nobody already connected has to consent again.
"""
import base64, json, re, time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlsplit
import requests
from loguru import logger

from .timewords import plural

CHANNEL = 'meeting'
NAMES = {'teams': 'Microsoft Teams', 'zoom': 'Zoom', 'fathom': 'Fathom', 'granola_notes': 'Granola', 'fireflies_notes': 'Fireflies', 'meetily': 'Meetily'}
KEYED = ('granola_notes', 'fireflies_notes', 'meetily')      # the cards that do nothing else
# how long a transcript may take to appear; how long notes alone wait for theirs; how often one card is asked, whatever clock polls it
LATE, SETTLE, EVERY = timedelta(days=2), timedelta(hours=3), 180
JOB = ('Write up this meeting from its transcript, give each thing the owner agreed to do a task of its own unless one already has it, '
       'and check back on what others owe them.')
_LOOKED, _NEXT, _IDS = {}, {}, {}      # card -> (when, what it said); meeting -> when to ask again; Teams join link -> meeting id


class NotTheirs(Exception):
    "This one meeting's words are not to be had, and why - the card's other meetings go on."


def _cfg(c) -> dict:
    try: v = json.loads(c.get('ConfigJson') or '{}')
    except (TypeError, ValueError): v = {}
    return v if isinstance(v, dict) else {}


def on(c) -> bool:
    "Does this card bring meetings in? Its Inbound switch; a Teams card's says chats, so its meetings have a switch beside it (`meetings`)."
    from .store import roles_of
    if c['Type'] not in NAMES or not c.get('Active'): return False
    if c['Type'] == 'teams': return bool(_cfg(c).get('meetings')) and _cfg(c).get('account_type') != 'personal'
    return bool(roles_of(c) & {'trigger', 'feed'})


def forget_off(store, cs):
    "A card switched off drops its starting point, so switching it on again is from then on - never the weeks it was off."
    for c in cs:
        if c['Type'] in NAMES and not on(c) and any(_cfg(c).get(k) for k in ('meetings_from', 'meetings_note')):
            store.merge_connector_config(c['ConnectorId'], {'meetings_from': None, 'meetings_at': None, 'meetings_note': None})
            _LOOKED.pop(c['ConnectorId'], None)


def _at(v) -> datetime | None:
    "A vendor's time (ISO, or unix ms) as this machine's wall clock; one with no offset is UTC, as every reader here asks for."
    if v in (None, ''): return None
    if isinstance(v, (int, float)): return datetime.fromtimestamp(v / 1000)
    try: d = datetime.fromisoformat(re.sub(r'(\.\d{6})\d+', r'\1', str(v)).replace('Z', '+00:00'))
    except ValueError: return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone().replace(tzinfo=None)
def _utc(d: datetime) -> str: return d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _said(r) -> str:
    "The vendor's own reason, short."
    try: j = r.json()
    except ValueError: return ''
    e = (j.get('error') or j.get('errors') or j) if isinstance(j, dict) else j
    if isinstance(e, list): e = e[0] if e else ''
    return ' '.join(str(e.get('message') or '' if isinstance(e, dict) else e).split())[:200]


def _ask(c, method, url, hint, ok=(), text=False, **kw):
    "One read. A refusal says who refused and the way on; a status in `ok` is no answer yet (None)."
    who = NAMES[c['Type']]
    try: r = requests.request(method, url, timeout=60, **kw)
    except requests.RequestException as e: raise RuntimeError(f'{who} could not be reached ({type(e).__name__}) - {hint}') from e
    if r.status_code in ok: return None
    if r.status_code == 429: raise RuntimeError(f'{who} rate-limited the read - it will catch up next sync')
    if r.status_code >= 400: raise RuntimeError(f'{who} said {r.status_code}' + (f' ("{w}")' if (w := _said(r)) else '') + f' - {hint}')
    return r.text if text else r.json()


def meeting(id, title, start, end=None, people=(), link=None, **kw) -> dict:
    return dict(id=str(id), title=' '.join(str(title or '').split()) or 'Untitled meeting', start=start, end=end or start,
                people=[(n or '', (a or '').lower()) for n, a in people if n or a], link=link, **kw)


# ── Microsoft Teams (Graph) ──────────────────────────────────────────────────────────────
# learn.microsoft.com: onlinemeeting-list-transcripts, calltranscript-get, onlinemeeting-get. The calendar says which meetings ended, the join
# link finds the online meeting (/me with a sign-in, /users/{id} with a company app), and its transcripts are read one by one.
SCOPES = 'Calendars.Read OnlineMeetings.Read OnlineMeetingTranscript.Read.All'
APPROVE = "your Microsoft 365 admin approves reading meeting transcripts once, with the approval link under What becomes work on the Teams card"
TRANSCRIPTS_OFF = ('your organisation has transcript access for apps switched off - a Teams admin turns it on in the Teams admin center: '
                   'Meetings, Meeting settings, Transcript API access, Microsoft Graph access')
NO_POLICY = ('the company app has no application access policy - a Teams admin grants it one with New-CsApplicationAccessPolicy and '
             'Grant-CsApplicationAccessPolicy (it can take 30 minutes)')
NOT_STARTED = 'no transcript yet - somebody has to start transcription in the meeting (More, Record and transcribe)'
PLAIN = 'application/vnd.microsoft.graph.transcript+text'


def teams_token(store, c) -> tuple:
    "(token, is it a person's sign-in): meetings' own token - the scopes ride on this one request, never on the card's sign-in."
    from . import channels
    cfg, sec, _ = channels.graph_creds(store, c)
    user = cfg.get('auth') == 'user'
    return channels.graph_token({**cfg, '_for': CHANNEL}, sec, scope=SCOPES if user else ''), user


def _graph(tok, url, text=False, **kw):
    from .channels import GRAPH
    h = {'Authorization': f'Bearer {tok}', **kw.pop('headers', {})}
    try: r = requests.request('get', url if url.startswith('http') else GRAPH + url, timeout=60, headers=h, **kw)
    except requests.RequestException as e: raise RuntimeError(f'Microsoft could not be reached ({type(e).__name__}) - trying again next sync') from e
    if r.status_code < 400: return r.text if text else r.json()
    try: e = r.json().get('error') or {}
    except ValueError: e = {}
    code, why = str((e.get('innerError') or e.get('innererror') or {}).get('code') or e.get('code') or ''), str(e.get('message') or '')
    if code == 'SpeakerAttributionNotAllowed': raise PermissionError(code)
    if code == 'GraphAccessToTranscriptsDisabled': raise RuntimeError(f'Meetings: {TRANSCRIPTS_OFF}')
    if 'application access policy' in why.lower(): raise RuntimeError(f'Meetings: {NO_POLICY}')
    if r.status_code == 429: raise RuntimeError('Microsoft rate-limited the meetings read - it will catch up next sync')
    if r.status_code == 402: raise RuntimeError(f'Meetings: Microsoft wants a licence or billing for this transcript ("{why[:160]}") - your Microsoft 365 admin sets it up')
    if r.status_code in (403, 404) and '/onlineMeetings' in url and not _no_role(r.status_code, why):
        raise NotTheirs('Microsoft does not hand you its transcript - the company that organised it keeps it')
    if r.status_code in (401, 403): raise RuntimeError(f'Microsoft said {r.status_code} to reading meetings ("{why[:160]}") - {APPROVE}')
    raise RuntimeError(f'Microsoft said {r.status_code} to reading meetings ("{why[:160]}") - trying again next sync')


def _no_role(status, why) -> bool: return status == 403 and ('role' in why.lower() or 'scope' in why.lower() or 'permission' in why.lower())


def _pages(tok, url, **kw):
    n = 0
    while url and n < 10:
        j = _graph(tok, url, **kw); kw.pop('params', None)          # the nextLink carries its own
        yield from j.get('value') or []
        url, n = j.get('@odata.nextLink'), n + 1


def found_teams(store, c, a, b, *, source_ids=None) -> list:
    tok, user = teams_token(store, c)
    bases = ['/me'] if user else []
    if not user:                          # an app reads people it is pointed at: this card's own users, by object id (onlineMeetings takes no address)
        for s in store.list_sources():
            if source_ids is not None and s['SourceId'] not in source_ids: continue
            if s['Channel'] != 'teams' or '@' not in (s['Address'] or '') or s.get('ConnectorId') not in (None, c['ConnectorId']): continue
            if s['Address'] not in _IDS: _IDS[s['Address']] = _graph(tok, f"/users/{quote(s['Address'])}", params={'$select': 'id'})['id']
            bases.append(f"/users/{_IDS[s['Address']]}")
        if not bases: raise RuntimeError('Meetings: this card reads with a company app and names nobody - add your address under Sources')
    out = []
    for base in bases:
        # ...a day earlier than asked: a series shares one online meeting, and its transcripts are told apart by the nearest occurrence
        evs = [e for e in _pages(tok, f'{base}/calendarView', headers={'Prefer': 'outlook.timezone="UTC"'}, params={
                   'startDateTime': _utc(a - timedelta(days=1)), 'endDateTime': _utc(b), '$top': 50, '$orderby': 'start/dateTime',
                   '$select': 'id,subject,start,end,organizer,attendees,isCancelled,onlineMeeting,webLink'})
               if (e.get('onlineMeeting') or {}).get('joinUrl') and not e.get('isCancelled')]
        when = {}
        for e in evs: when.setdefault(e['onlineMeeting']['joinUrl'], []).append(_at(e['start']['dateTime']))
        for e in evs:
            ps = [(e.get('organizer') or {}).get('emailAddress') or {}, *((x.get('emailAddress') or {}) for x in e.get('attendees') or []
                  if x.get('type') != 'resource' and (x.get('status') or {}).get('response') != 'declined')]
            join = e['onlineMeeting']['joinUrl']
            out.append(meeting(e['id'], e.get('subject'), _at(e['start']['dateTime']), _at(e['end']['dateTime']),
                               dict.fromkeys((p.get('name'), p.get('address')) for p in ps), e.get('webLink') or join,
                               base=base, join=join, series=when[join], tok=tok))
    return out


def words_teams(store, c, m) -> dict:
    tok, base = m['tok'], m['base']
    if (key := (base, m['join'])) not in _IDS:
        hit = _graph(tok, f'{base}/onlineMeetings', params={'$filter': "JoinWebUrl eq '{}'".format(m['join'].replace("'", "''"))}).get('value')
        if not hit: raise NotTheirs('Microsoft lists no online meeting behind its link for you')
        _IDS[key] = hit[0]['id']
    at = f'{base}/onlineMeetings/{quote(_IDS[key], safe="")}/transcripts'
    near = lambda t: min(m['series'], key=lambda s: abs(s - t))
    ts = sorted(((_at(t.get('createdDateTime')), t) for t in _pages(tok, at) if t.get('createdDateTime')), key=lambda x: x[0])
    ts = [t for s, t in ts if near(s) == m['start'] and abs(s - m['start']) < timedelta(hours=12)]
    if not ts: return {'why': NOT_STARTED}
    if any((e := _at(t.get('endDateTime'))) and e > datetime.now() - timedelta(minutes=2) for t in ts): return {'why': 'it is still being transcribed'}
    files, said = [], ''
    for i, t in enumerate(ts, 1):
        url, fn = f"{at}/{quote(t['id'], safe='')}/content", f"transcript{'' if len(ts) == 1 else f'-{i}'}.vtt"
        try: files.append((fn, _graph(tok, url, text=True, params={'$format': 'text/vtt'})))
        except PermissionError:           # the tenant hands out transcripts without names: the words are still the meeting's
            files.append((fn, _graph(tok, url, text=True, headers={'Accept': PLAIN})))
            said = "Your organisation gives apps no speaker names (Teams admin center: Transcript API access, Include speaker attribution)."
    return {'files': files, 'said': said}


# ── Zoom (developers.zoom.us/docs/api/meetings: cloud recordings, their transcript file, the AI Companion summary) ───────────
ZOOM = 'https://api.zoom.us/v2'
ZOOM_HINT = ('open the Zoom card and sign in again; the app needs the cloud recording and meeting summary read scopes, and your Zoom plan '
             'cloud recording with audio transcripts')


def _zoom(store, c, url, **kw):
    from . import inboxes
    host = urlsplit(url).hostname or ''
    if not (host == 'zoom.us' or host.endswith('.zoom.us')): raise RuntimeError('Zoom named a transcript outside zoom.us, so it was not fetched')
    return _ask(c, 'get', url, ZOOM_HINT, headers=inboxes._bear(store, c), **kw)


def found_zoom(store, c, a, b) -> list:
    out, tok = [], ''
    for _ in range(10):
        j = _zoom(store, c, f'{ZOOM}/users/me/recordings', params={'from': f'{a - timedelta(days=1):%Y-%m-%d}', 'to': f'{b + timedelta(days=1):%Y-%m-%d}',
                                                                  'page_size': 100, **({'next_page_token': tok} if tok else {})})
        for m in j.get('meetings') or []:
            s = _at(m.get('start_time'))
            if s: out.append(meeting(m['uuid'], m.get('topic'), s, s + timedelta(minutes=int(m.get('duration') or 0)), link=m.get('share_url'),
                                     files=m.get('recording_files') or []))
        if not (tok := j.get('next_page_token')): break
    return out


def words_zoom(store, c, m) -> dict:
    urls = [f['download_url'] for f in m['files'] if f.get('file_type') == 'TRANSCRIPT' and f.get('download_url')]
    files = [(f"transcript{'' if len(urls) == 1 else f'-{i}'}.vtt", _zoom(store, c, u, text=True)) for i, u in enumerate(urls, 1)]
    # ...the summary is AI Companion's, on some plans only: never what holds a transcript back
    try: s = _zoom(store, c, f"{ZOOM}/meetings/{quote(quote(m['id'], safe=''), safe='')}/meeting_summary", ok=(400, 403, 404)) or {}
    except RuntimeError as e: s = {}; logger.debug(f'zoom: no summary for a meeting - {e}')
    return {'files': files, 'notes': s.get('summary_content') or '', 'why': 'no transcript yet - Zoom makes one for a cloud recording with Audio transcript on'}


# ── Fathom (developers.fathom.ai) ────────────────────────────────────────────────────────
FATHOM, FATHOM_HINT = 'https://api.fathom.ai/external/v1', 'check the API key on the Fathom card (Fathom: User Settings, then API Access)'
def _fathom(c, path, **kw): return _ask(c, 'get', FATHOM + path, FATHOM_HINT, headers={'X-Api-Key': c.get('Secret') or ''}, **kw)


def found_fathom(store, c, a, b) -> list:
    out, cur = [], ''
    for _ in range(10):
        j = _fathom(c, '/meetings', params={'created_after': _utc(a), 'include_summary': 'true', **({'cursor': cur} if cur else {})})
        for m in j.get('items') or []:
            by = m.get('recorded_by') or {}
            ps = dict.fromkeys([(by.get('name'), by.get('email')), *((i.get('name'), i.get('email')) for i in m.get('calendar_invitees') or [])])
            s = _at(m.get('recording_start_time') or m.get('created_at'))
            out.append(meeting(m['recording_id'], m.get('title') or m.get('meeting_title'), s, _at(m.get('recording_end_time')), ps, m.get('url'),
                               notes=(m.get('default_summary') or {}).get('markdown_formatted') or ''))
        if not (cur := j.get('next_cursor')): break
    return out


def words_fathom(store, c, m) -> dict:
    ls = (_fathom(c, f"/recordings/{m['id']}/transcript", ok=(404,)) or {}).get('transcript') or []
    return {'files': _file(f"[{x.get('timestamp') or ''}] {(x.get('speaker') or {}).get('display_name') or 'Someone'}: {x.get('text') or ''}" for x in ls),
            'notes': m['notes'], 'why': 'Fathom has no transcript for it yet'}


def _file(lines) -> list: return [('transcript.txt', t)] if (t := '\n'.join(lines)) else []


# ── Granola (docs.granola.ai: the public API lists a note once its summary is written) ─────────────────────────────────
GRANOLA, GRANOLA_HINT = 'https://public-api.granola.ai/v1', 'check the API key on the Granola card (Granola: Settings, then API - it needs a Business or Enterprise plan)'
def _granola(c, path, **kw): return _ask(c, 'get', GRANOLA + path, GRANOLA_HINT, headers=_bearer(c), **kw)
def _bearer(c) -> dict: return {'Authorization': f"Bearer {c.get('Secret') or ''}", 'Accept': 'application/json'}


def found_granola_notes(store, c, a, b) -> list:
    out, cur = [], ''
    for _ in range(10):
        j = _granola(c, '/notes', params={'created_after': _utc(a), 'page_size': 30, **({'cursor': cur} if cur else {})})
        out += [meeting(n['id'], n.get('title'), _at(n.get('created_at')), people=[((n.get('owner') or {}).get('name'), (n.get('owner') or {}).get('email'))])
                for n in j.get('notes') or []]
        if not (j.get('hasMore') and (cur := j.get('cursor'))): break
    return out


def words_granola_notes(store, c, m) -> dict:
    n, big = _granola(c, f"/notes/{m['id']}", params={'include': 'transcript'}, ok=(413,)), None
    if n is None:                         # too long for one answer: the note, then its transcript in pages
        n, big, cur = _granola(c, f"/notes/{m['id']}"), [], ''
        for _ in range(200):
            j = _granola(c, f"/notes/{m['id']}/transcript", params={'page_size': 100, **({'cursor': cur} if cur else {})})
            big += j.get('transcript') or []
            if not (j.get('hasMore') and (cur := j.get('cursor'))): break
    def who(s): return s.get('name') or ('Me' if s.get('attribution') == 'me' else s.get('diarization_label') or 'Someone else')
    return {'files': _file(f"[{x.get('start_time') or ''}] {who(x.get('speaker') or {})}: {x.get('text') or ''}" for x in (big or n.get('transcript') or [])),
            'notes': n.get('summary_markdown') or n.get('summary_text') or '', 'link': n.get('web_url'),
            'people': [*m['people'], *((p.get('name') or '', (p.get('email') or '').lower()) for p in n.get('attendees') or [])],
            'why': 'Granola has no transcript for it'}


# ── Fireflies (docs.fireflies.ai: GraphQL) ───────────────────────────────────────────────
FLIES, FLIES_HINT = 'https://api.fireflies.ai/graphql', 'check the API key on the Fireflies card (Fireflies: Settings, then Developer settings)'
def _flies(c, query, **v) -> dict:
    j = _ask(c, 'post', FLIES, FLIES_HINT, headers=_bearer(c), json={'query': query, 'variables': v})
    if j.get('errors'):                   # GraphQL says no inside a 200
        raise RuntimeError(f"Fireflies said \"{str((j['errors'][0] or {}).get('message') or 'no')[:200]}\" - {FLIES_HINT}")
    return j.get('data') or {}


def found_fireflies_notes(store, c, a, b) -> list:
    out = []
    for skip in range(0, 500, 50):
        xs = _flies(c, 'query($from: DateTime, $to: DateTime, $skip: Int) { transcripts(fromDate: $from, toDate: $to, mine: true, limit: 50, skip: $skip) '
                       '{ id title date duration organizer_email participants transcript_url is_live } }', **{'from': _utc(a), 'to': _utc(b), 'skip': skip}).get('transcripts') or []
        for t in xs:
            if t.get('is_live') or not (s := _at(t.get('date'))): continue
            ps = dict.fromkeys(p.strip() for x in [t.get('organizer_email'), *(t.get('participants') or [])] for p in str(x or '').split(',') if p.strip())
            out.append(meeting(t['id'], t.get('title'), s, s + timedelta(minutes=float(t.get('duration') or 0)), [('', p) for p in ps], t.get('transcript_url')))
        if len(xs) < 50: break
    return out


def words_fireflies_notes(store, c, m) -> dict:
    t = _flies(c, 'query($id: String!) { transcript(id: $id) { sentences { speaker_name text } summary { overview action_items } } }', id=m['id']).get('transcript') or {}
    s = t.get('summary') or {}
    return {'files': _file(f"{x.get('speaker_name') or 'Someone'}: {x.get('text') or ''}" for x in t.get('sentences') or []),
            'notes': '\n\n'.join(x for x in (s.get('overview'), s.get('action_items') and f"Action items:\n{s['action_items']}") if x),
            'why': 'Fireflies has not finished its transcript'}


# ── Meetily (docs.meetily.ai/developers: its Automation API, on this computer) ─────────────────────────────────────────
MEETILY, MEETILY_HINT = 'http://127.0.0.1:8420', ('open Meetily (PRO) and turn on Settings, PRO, Integrations, Automation API; then make a key with '
                                                 'read, allow it, and paste it on the Meetily card')
def _meetily(c, path, **kw): return _ask(c, 'get', (_cfg(c).get('base_url') or MEETILY).rstrip('/') + path, MEETILY_HINT, headers=_bearer(c), **kw)


def found_meetily(store, c, a, b) -> list:
    out = []
    for off in range(0, 2000, 200):
        j = _meetily(c, '/v1/meetings', params={'limit': 200, 'offset': off})
        out += [meeting(m['id'], m.get('title'), s, touched=_at(m.get('updated_at'))) for m in j.get('meetings') or []
                if (s := _at(m.get('created_at'))) and s >= a]
        if off + 200 >= int(j.get('total') or 0): break
    return out


def words_meetily(store, c, m) -> dict:
    # its own rendered document, notes and transcript together; one still being written keeps changing (`updated_at`)
    if m['touched'] and m['touched'] > datetime.now() - timedelta(minutes=5): return {'why': 'Meetily is still working on it'}
    t = _meetily(c, f"/v1/meetings/{quote(m['id'], safe='')}/export", params={'format': 'md'}, ok=(404,), text=True)
    return {'files': [('meeting.md', t)] if (t or '').strip() else [], 'why': 'Meetily has nothing written for it yet'}


FOUND = {t: globals()[f'found_{t}'] for t in NAMES}
WORDS = {t: globals()[f'words_{t}'] for t in NAMES}


# ── the one road ─────────────────────────────────────────────────────────────────────────
def _from(store, c) -> datetime:
    "When this card began bringing meetings in: now, the first time it is asked."
    if (d := _at_local(_cfg(c).get('meetings_from'))): return d
    now = datetime.now().replace(microsecond=0)
    store.merge_connector_config(c['ConnectorId'], {'meetings_from': str(now)})
    return now
def _at_local(v): return datetime.fromisoformat(v) if v else None


def check(store, c) -> str:
    "What the card's Test adds: the meetings read, for real."
    if not c.get('Secret') and c['Type'] in KEYED: raise RuntimeError(f"no key saved - {dict(granola_notes=GRANOLA_HINT, fireflies_notes=FLIES_HINT, meetily=MEETILY_HINT)[c['Type']]}")
    now = datetime.now(); _LOOKED.pop(c['ConnectorId'], None)          # ...and what he just fixed is asked again at the next sync
    n = sum(1 for m in FOUND[c['Type']](store, c, now - timedelta(days=1), now) if m['end'] <= now)
    if not on(c): return f'meetings read OK ({plural(n, "meeting")} in the last day) - switch on Inbound and each one that finishes from then on comes in'
    return f"meetings read OK ({plural(n, 'meeting')} in the last day) - each one that finishes comes in from {_from(store, c):%Y-%m-%d %H:%M} on"


def poll(store, c, errors: list, llm=None, file_only: bool = False) -> int:
    "File every meeting that finished and has its words. What went wrong joins `errors` (the card's line); what is still waited for, its note."
    t, cid, now, clock, n = c['Type'], c['ConnectorId'], datetime.now(), time.monotonic(), 0
    if (was := _LOOKED.get(cid)) and clock - was[0] < EVERY: errors += was[1]; return 0
    first, bad, wait, none_of_his = _from(store, c), [], [], 0
    since = max(first, min(_at_local(_cfg(c).get('meetings_at')) or now, now) - LATE, now - timedelta(days=28))
    from . import senders
    own = senders.own_addresses(store)
    try: ms = FOUND[t](store, c, since, now)
    except Exception as e: ms, bad = [], [_line(e)]
    for m in ms:
        ext = f"{CHANNEL}:{t}:{m['id']}"
        if not m['start'] or m['end'] > now or m['end'] < since or store.message_exists(ext): continue
        # ...a team's shared recordings are not all his: where the card says who was there and he was not, it is not his meeting
        if own and (who := {a for _, a in m['people'] if a}) and not who & own and t != 'teams': none_of_his += 1; continue
        if (due := _NEXT.get(ext)) and due[0] > clock: wait.append((m, due[1])); continue
        try: w = WORDS[t](store, c, m)
        except NotTheirs as e: w = {'why': str(e)}
        except Exception as e:
            if (line := _line(e)) not in bad: bad.append(line)
            if len(bad) > 2: break
            continue
        age = now - m['end']
        if not w.get('files') and not (w.get('notes') and age > SETTLE):
            why = w.get('why') or 'its notes and transcript are not ready'
            _NEXT[ext] = (clock + min(max(EVERY, age.total_seconds() / 6), 7200), why); wait.append((m, why)); continue
        try: n += _arrive(store, c, m, w, ext, llm, file_only)
        except Exception as e: bad.append(_line(e))
        _NEXT.pop(ext, None)
    note = '; '.join([*(f'"{m["title"][:60]}" ({m["start"]:%b %d}): {why}' for m, why in wait[:3]), *([f'{len(wait) - 3} more like it'] if len(wait) > 3 else []),
                      *([f'{plural(none_of_his, "meeting")} left out - none of your addresses is on {"it" if none_of_his == 1 else "them"}'] if none_of_his else [])])
    keep = {**({'meetings_note': note or None} if note != (_cfg(c).get('meetings_note') or '') else {}),
            **({'meetings_at': str(now.replace(microsecond=0))} if not bad and ((a := _at_local(_cfg(c).get('meetings_at'))) is None or now - a > timedelta(hours=1)) else {})}
    if keep: store.merge_connector_config(cid, keep)
    _LOOKED[cid] = (clock, bad); errors += bad
    return n


def _line(e) -> str:
    logger.warning(f'meetings read failed: {type(e).__name__}: {e}')
    return str(e)[:400] if isinstance(e, RuntimeError) else f'Meetings could not be read ({type(e).__name__}: {str(e)[:160]}) - trying again next sync'


def _arrive(store, c, m, w, ext, llm, file_only) -> int:
    from .channels import arrive
    people, files = list(dict.fromkeys(w.get('people') or m['people'])), w.get('files') or []
    span = f"{m['start']:%Y-%m-%d %H:%M}" + (f"-{m['end']:%H:%M}" if m['end'] > m['start'] else '')
    who = ', '.join(f'{n} ({a})' if n and a else n or a for n, a in people[:40])
    body = '\n'.join(x for x in (f"[Meeting that finished, from {NAMES[c['Type']]}]", f'When: {span}', who and f'Invited: {who}',
                                 f"Transcript: {', '.join(f for f, _ in files)}, attached whole" if files else f"Transcript: none - {w.get('why') or ''}",
                                 w.get('said'), w.get('notes') and f"\nNotes:\n{w['notes'][:20000]}") if x)
    raw = [(f, t.encode('utf-8')) for f, t in files]
    out = arrive(store, {'external_id': ext, 'conversation_id': ext, 'channel': CHANNEL, 'subject': m['title'][:300], 'body': body,
                         'from_name': NAMES[c['Type']], 'sent_at': f"{m['end']:%Y-%m-%d %H:%M:%S}", 'source_link': w.get('link') or m['link'],
                         'source_name': f"{NAMES[c['Type']]} meetings", 'mail_meta': {'people': [list(p) for p in people], 'atts': len(raw)}},
                 [{'name': f, 'contentType': 'text/plain', 'size': len(b), 'contentBytes': base64.b64encode(b).decode()} for f, b in raw],
                 llm=llm, file_only=file_only)
    return int(out['status'] != 'duplicate')


# ── what the rest of the app asks ────────────────────────────────────────────────────────
def as_task(v: dict) -> dict:
    "A finished meeting is ONE task of its own, its agent's: triage still names it and reads it for danger, and files nothing away."
    return {**{k: x for k, x in v.items() if k not in ('same_as', 'serves', 'workflow', 'asks_owner', 'same_notice')}, 'intent': 'task', 'kind': 'general'}


def job(store, tid) -> str:
    "The one sentence a meeting's agent is asked with; '' on any other task."
    ms = store.list_messages(tid)
    return JOB if ms and ms[0].get('Channel') == CHANNEL else ''
