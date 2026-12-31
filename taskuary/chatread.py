"""Read live chat history through the same cards and watched sources as the poller.

Only dates and provider cursors leave Taskuary. Match search terms locally. A page
keeps its place in memory, never a credential, a message body or a poll watermark.
"""
from collections import deque
from datetime import date, datetime, timedelta, timezone
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from urllib.parse import quote

import requests

from . import connectorcatalog

TOOL = 'read_chat_history'
KINDS = {c['type'] for c in connectorcatalog.cards() if c.get('history_tool') == TOOL}
SIZE = 50
_lock = Lock()


def sources(store, tid, connector_id=None):
    from . import demo, teamsweb, workstreams
    from .store import roles_of
    if demo.enabled() or not hasattr(store, 'list_sources'): return {}
    allowed = workstreams.wall(store, tid)
    cards = {c['ConnectorId']: c for c in store.list_connectors()
             if c['Type'] in KINDS and c.get('Active') and 'tool' in roles_of(c)
             and (connector_id in (None, '') or str(c['ConnectorId']) == str(connector_id))
             and allowed(c['ConnectorId']) and not (c['Type'] == 'teams' and teamsweb.personal(c))}
    out = {}
    for s in store.list_sources():
        c = cards.get(s.get('ConnectorId'))
        address = s.get('Address')
        if c and address and address != '*' and c['Type'] == s['Channel'] and allowed(address, s['Channel']):
            if tid and s.get('Workstream') and s['Workstream'] != workstreams.of_task(store, tid):
                from .general import is_dock
                if not is_dock(store.get_task(tid)): continue
            out[(c['ConnectorId'], s['SourceId'], s['Channel'], address)] = c
    return out


def transcripts(store, tid, transcript, connector_id=None, since='', until='', subject='', offset=0, **extra):
    """Resolve a selection against the current task's permitted calendar on every read. No imports or sync changes."""
    from hashlib import sha256
    from . import channels, meetings, workstreams
    if any(extra.values()): return 'For transcripts use dates, subject, connector_id and offset only.'
    now = datetime.now()
    try:
        end = datetime.fromisoformat(until + 'T00:00:00') + timedelta(days=1) if until else now + timedelta(seconds=1)
        start = datetime.fromisoformat(since + 'T00:00:00') if since else end - timedelta(days=7)
    except (ValueError, OverflowError):
        return 'Use YYYY-MM-DD dates.'
    if not timedelta(0) < end - start <= timedelta(days=31) or offset < 0:
        return 'Use an inclusive range of at most 31 days and a nonnegative offset.'
    cards = {}
    for (cid, sid, kind, _), card in sources(store, tid, connector_id).items():
        if kind == 'teams' and meetings.on(card):
            cards.setdefault(cid, set()).add(sid)
    if not cards:
        return "Check Teams > Inbound > Finished meetings, the tool role and this task's access to the Teams source."
    lines = []
    for cid, ids in cards.items():
        card = store.get_connector(cid, with_secret=True)
        if not card or not meetings.on(card): continue
        cfg, _, borrowed = channels.graph_creds(store, card)
        if borrowed and not workstreams.wall(store, tid)(cfg['_cid']): continue
        try:
            rows = meetings.found_teams(store, card, start, end, source_ids=ids)
            for m in sorted(rows, key=lambda r: r['start'], reverse=True):
                if not start <= m['end'] < end or m['end'] > now or subject.casefold() not in m['title'].casefold(): continue
                key = sha256(f"{cid}|{m['base']}|{m['id']}|{m['start']}".encode()).hexdigest()[:20]
                if transcript == 'list':
                    lines.append(f"{m['start']:%Y-%m-%d %H:%M} connector_id={cid} transcript={key} {m['title']}")
                elif transcript == key:
                    result = meetings.words_teams(store, card, m)
                    body = '\n'.join(text for _, text in result.get('files', []))
                    if not body: return result.get('why') or 'No transcript available.'
                    stop = offset + 10000
                    more = f'Continue with offset={stop} and the same filters.' if stop < len(body) else 'End of transcript.'
                    return body[offset:stop] + '\n' + more
        except meetings.NotTheirs as e:
            return str(e)
        except RuntimeError as e:
            lines.append(f'Teams connector {cid}: {e}')
    return '\n'.join(lines) or 'No matching completed Teams meeting. Check dates, connector and meeting ID.'


def _graph(token, url, params):
    from .channels import GRAPH
    if not url.startswith(GRAPH + '/'): raise ValueError('Unexpected Graph page')
    r = requests.get(url, headers={'Authorization': 'Bearer ' + token}, params=params, timeout=10, allow_redirects=False)
    r.raise_for_status()
    return r.json()


def _teams(store, card, address, room, cursor, end, allowed, tokens):
    from . import channels
    cid = card['ConnectorId']
    if cid not in tokens:
        cfg, secret, borrowed = channels.graph_creds(store, card)
        if borrowed and not allowed(cfg['_cid']): raise PermissionError
        tokens[cid] = channels.graph_token(cfg, secret), cfg.get('auth') == 'user'
    token, delegated = tokens[cid]
    if not room:
        user = 'me' if delegated else 'users/' + quote(address, safe='')
        url = f'{channels.GRAPH}/{user}/chats'
        params = {'$top': SIZE, '$expand': 'members'}
    else:
        url = f"{channels.GRAPH}/chats/{quote(room, safe='')}/messages"
        params = {'$top': SIZE, '$orderby': 'createdDateTime desc'}
        if end: params['$filter'] = f'createdDateTime lt {end}'
    data = _graph(token, cursor or url, None if cursor else params)
    rows, more = data.get('value', []), data.get('@odata.nextLink')
    if not room:
        chats = [(m['id'], m.get('topic') or ', '.join(p.get('displayName') or '' for p in m.get('members', [])))
                 for m in rows]
        return [], more, chats
    messages = []
    for m in rows:
        if m.get('deletedDateTime') or m.get('messageType', 'message') != 'message': continue
        who = (m.get('from') or {}).get('user') or {}
        body = m.get('body') or {}
        text = body.get('content') or ''
        if body.get('contentType') == 'html': text = channels._clean(text)
        messages.append((m['createdDateTime'], who.get('displayName') or who.get('id'), text, m['id']))
    return messages, more, []


def _room(store, c, room, cursor, end):
    """One provider page as (time, sender, text, id), newest first."""
    from . import channels, chatservers, devtools
    kind, path = c['Type'], quote(room, safe='')
    def after(key): return {key: cursor} if cursor else {}
    if kind == 'slack':
        latest = {'latest': str(datetime.fromisoformat(end.replace('Z', '+00:00')).timestamp())} if end else {}
        data = channels._slack(c['Secret'], 'conversations.history', channel=room, limit=SIZE, **latest, **after('cursor'))
        return [(float(m['ts']), m.get('username') or m.get('user'), m.get('text'), m['ts'])
                for m in data['messages'] if channels.slack_said(m)], (data.get('response_metadata') or {}).get('next_cursor')
    if kind == 'discord':
        rows = devtools._discord(c, 'get', f'/channels/{path}/messages', params={'limit': SIZE, **after('before')})
        return [(m['timestamp'], m['author'].get('username'), m.get('content'), m['id']) for m in rows], (
            rows[-1]['id'] if len(rows) == SIZE else None)
    if kind == 'google_chat':
        space = quote(room.removeprefix('spaces/'), safe='')
        params = {'pageSize': SIZE, 'orderBy': 'createTime desc', **after('pageToken')}
        if end: params['filter'] = f'createTime < "{end}"'
        data = chatservers._gc(store, c, 'get', f'/spaces/{space}/messages', params=params)
        return [(m['createTime'], m.get('sender', {}).get('displayName'), m.get('text'), m['name'])
                for m in data.get('messages', [])], data.get('nextPageToken')
    if kind == 'mattermost':
        data = chatservers._mm(c, 'get', f'/channels/{path}/posts', params={'per_page': SIZE, **after('before')})
        ids = data['order']
        return [(m['create_at'] / 1000, m.get('user_id'), m.get('message'), m['id'])
                for m in (data['posts'][i] for i in ids) if not m.get('delete_at')], ids[-1] if len(ids) == SIZE else None
    if kind == 'matrix':
        data = chatservers._mx(c, 'get', f'/rooms/{path}/messages', params={'dir': 'b', 'limit': SIZE, **after('from')})
        return [(m['origin_server_ts'] / 1000, m.get('sender'), m['content'].get('body'), m['event_id'])
                for m in data['chunk'] if m['type'] == 'm.room.message'], data.get('end')
    if kind == 'rocketchat':
        params = {'roomId': room, 'count': SIZE, **after('latest')}
        if end and not cursor: params['latest'] = end
        rows = chatservers._rc(c, 'get', '/channels.history', params=params)['messages']
        return [(m['ts'], m.get('u', {}).get('username'), m.get('msg'), m['_id'])
                for m in rows if not m.get('t')], rows[-1]['ts'] if len(rows) == SIZE else None
    raise ValueError('Unsupported chat connection')


def _resume(store, tid, page, available, filters):
    if not page:
        return deque((key, '' if key[2] == 'teams' else key[3], '', '', 0) for key in available), filters
    with _lock:
        saved = getattr(store, '_chat_pages', {}).get(page)
    if not saved or saved[0] < monotonic() or saved[1] != tid:
        raise ValueError('Invalid or expired history page. Start a new search.')
    return deque(saved[2]), saved[3]


def _save(store, tid, queue, filters):
    key = token_urlsafe(16)
    with _lock:
        if not hasattr(store, '_chat_pages'): store._chat_pages = {}
        pages = store._chat_pages
        while pages and (len(pages) >= 128 or next(iter(pages.values()))[0] < monotonic()):
            del pages[next(iter(pages))]
        pages[key] = (monotonic() + 600, tid, tuple(queue), filters)
    return key


def supplement(store, tid, hits, query='', sender='', subject='', since='', until='', limit=10):
    """Search older chats on a miss, a partial match or an explicit time window."""
    if not any((query, sender, subject, since, until)): return ''
    if hits and not (since or until or hits[0].get('missing') or hits[0].get('own')):
        return 'For older or missing chat context use read_chat_history or taskuary --search WORDS --live-chat.' if sources(store, tid) else ''
    return read(store, tid, query, sender, subject, since, until, limit=limit)


def read(store, tid, *args, **kwargs):
    from . import origin
    if not tid or not store.get_task(tid) or origin.stranger(store, tid): raise ValueError('Private history is unavailable.')
    return _read(store, tid, *args, **kwargs)


def owner_read(store, params):
    """The owner's Assistant and Advisor use the same card reads as task agents."""
    from .agenttools import _out
    fields = {k: str(params.get(k) or '') for k in ('query', 'sender', 'subject', 'since', 'until', 'connector_id', 'page')}
    try: return _out(_read(store, None, **fields) or 'No enabled chat history source.', fence_it=True)
    except ValueError as exc: return f'No history read. {exc}'


def _read(store, tid, query='', sender='', subject='', since='', until='', connector_id=None, page='', limit=10):
    from . import agentchannels, agenttools, mailsearch, remote_assistant, workstreams
    available = sources(store, tid, connector_id)
    queue, filters = _resume(store, tid, page, available, (query, sender, subject, since, until))
    query, sender, subject, since, until = filters
    lo, hi = mailsearch._day(since, 'since'), mailsearch._day(until, 'until')
    if lo and hi and lo > hi: raise ValueError('since must be on or before until')
    end = ''
    if hi and hi != '9999-12-31':
        midnight = datetime.combine(date.fromisoformat(hi) + timedelta(days=1), datetime.min.time())
        end = midnight.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    terms = query.casefold().split()
    allowed = workstreams.wall(store, tid)
    hits, errors, tokens, checked = [], set(), {}, set()
    maximum = max(1, min(10, int(limit or 10)))
    deadline = monotonic() + 12
    for _ in range(8):
        if not queue or len(hits) >= maximum or monotonic() > deadline: break
        key, room, label, cursor, offset = queue.popleft()
        cid, _, kind, address = key
        if key not in available:
            errors.add('A source is no longer available')
            continue
        if room and subject.casefold() not in f'{label} {room}'.casefold(): continue
        if room and (agentchannels.bound(store, kind, room) or remote_assistant.chat_of(available[key]) == room): continue
        name = f'{kind} #{cid}'
        checked.add(name)
        try:
            card = store.get_connector(cid, with_secret=True)
            if kind == 'teams':
                rows, more, chats = _teams(store, card, address, room, cursor, end, allowed, tokens)
                queue.extend((key, chat, title[:160], '', 0) for chat, title in chats if chat)
            else:
                rows, more = _room(store, card, room, cursor, end)
            for i, (at, who, body, mid) in enumerate(rows[offset:], offset):
                when = (datetime.fromtimestamp(at) if isinstance(at, (float, int)) else
                        datetime.fromisoformat(at.replace('Z', '+00:00')).astimezone()).strftime('%Y-%m-%d %H:%M:%S')
                if lo and when[:10] < lo:
                    more = None
                    break
                if hi and when[:10] > hi: continue
                text = ' '.join((body or '').split())
                if not text or sender.casefold() not in (who or '').casefold(): continue
                if not all(w in f'{label} {who} {text}'.casefold() for w in terms): continue
                # A live copy must respect a trust hold on the same saved message.
                external = f'{kind}:{room}:{mid}' if kind in ('teams', 'slack') else f'{kind}:{mid}'
                saved = store.message_by_external(external)
                if saved and (not mailsearch.mine(store, tid, saved) or agenttools.unvouched(store, tid, {'id': saved['MessageId']})): continue
                hits.append(f'[{name} / {label or room} / {mid}] {when} {who or "unknown"}: {text[:650]}' +
                            ('… [truncated]' if len(text) > 650 else ''))
                if len(hits) == maximum:
                    if i + 1 < len(rows):
                        queue.appendleft((key, room, label, cursor, i + 1))
                        more = None
                    break
            if more and more != cursor: queue.append((key, room, label, more, 0))
        except Exception:
            errors.add(f'{name} could not read part of the history. Check sign-in, permissions or rate limits.')
    if not checked and not queue and not errors: return ''
    head = 'Live chat history checked on ' + ', '.join(sorted(checked)) if checked else 'Live chat history'
    if queue: head += f' (more available, page={_save(store, tid, queue, filters)} for read_chat_history or --chat-page)'
    return '\n'.join([head, *sorted(errors), *(hits or ['No matching text on this page.'])])
