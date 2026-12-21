"""THE MAILBOX ITSELF, READ-ONLY - ONE READ FOR EVERY ROAD (the owner, 2026-11-24: "the Advisor should look at Taskuary AND the connector
itself"; 2026-12-02, to "one mailbox read tool (any folder, any date range) for every agent": "Yes").

Taskuary's stored mail is a window: a sent mail it never read back, a reply that landed outside the sync window, a thread older than
the first sync are only in the mailbox. His live task, 2026-12-02: asked to test a skill on six months of his Inbox and Sent, an agent
found only the saved store (little before August) and a Graph read the Advisor alone could call - so it handed him a browser sign-in to
the mailbox Taskuary was already connected to. This reads the connected mailbox directly - Graph for Outlook, IMAP for Gmail and IMAP
cards - in any folder (the Inbox, Sent, the whole mailbox, one by its name), over any dates, by the other side and words, a page at a
time: each page says how many there are and whether more remain, and the token that reads on. One road: a task agent's read_mailbox
(agenttools), the Assistant's mailbox.read (concierge) and the Advisor's mailbox read (lookout) all call `read` and `says`.

It never sends, moves, flags or marks anything: Graph is only GET, an IMAP folder is SELECTed read-only and fetched with BODY.PEEK.
One hit shape for every provider: {id, box, folder, at, from, to, subject, conv, snippet}. A box or folder that could not be asked is said
in `errors`, never taken as "nothing there". `id` reads that mail whole (message): the walk, 2026-12-10, listed two mails by their first
words alone, and the agent could not tell him whether they needed replies.
"""
import base64, email, email.utils, hashlib, json, re
from datetime import date, timedelta
from urllib.parse import quote
from loguru import logger

TOOL, KINDS = 'read_mailbox', ('outlook', 'gmail', 'imap')     # its name where an agent calls it; the cards it reads
SNIP, PER, SHOWN = 300, 40, (90, 110)                           # a hit's snippet; a page's most hits; a line's subject and snippet
ALL, BOTH = 'all', ('inbox', 'sent')
# ...each folder by what the owner calls it; Graph's well-known names, the rest found by their own name
NAMED = {'inbox': 'inbox', 'sent': 'sent', 'sent items': 'sent', 'sentitems': 'sent', 'sent mail': 'sent', 'all': ALL, 'all mail': ALL}
GRAPH_WELL = {'inbox': 'inbox', 'sent': 'sentitems', 'drafts': 'drafts', 'archive': 'archive', 'deleted items': 'deleteditems',
              'deleteditems': 'deleteditems', 'junk email': 'junkemail', 'junkemail': 'junkemail'}
SELECT = 'id,subject,from,toRecipients,sentDateTime,receivedDateTime,conversationId,bodyPreview'
KEPT = 20000                                                     # ...the newest of them, while this process lives
LISTED, ID = {}, re.compile(r'\s*\[?(b[0-9a-f]{8})\]?\s*')      # the mails a page listed, by the short id it gave each: id -> (box, folder, the provider's own key)


def boxes(store, tid=None) -> list:
    """[(the mailbox address, its connector with its secret)] for each connected mailbox this reads (outbound.mailboxes) - for the agent on
    task `tid`, those it may use (workstreams.may_use)."""
    from .outbound import mailboxes
    out = []
    for m in mailboxes(store, tid):
        c = store.get_connector(m['connector_id'], with_secret=True)
        if c and c.get('Active') and c.get('Type') in KINDS: out.append((m['address'], c))
    return out


def _clean(s, n=120) -> str: return ' '.join(str(s or '').replace('"', '').split())[:n]
def folder_of(f) -> str:
    "A folder as asked: 'inbox', 'sent', 'all', or its own name."
    f = ' '.join(str(f or '').split())
    return NAMED.get(f.lower(), f)
def _seal(d: dict) -> str: return base64.urlsafe_b64encode(json.dumps(d, separators=(',', ':')).encode()).decode().rstrip('=')
def _open(page) -> dict | None:
    "The cursors a page token carries ({box|folder: [cursor, read so far]}); None for no token. One not given by `read` is a ValueError."
    p = str(page or '').strip()
    if not p: return None
    try: d = json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)))
    except ValueError: d = None
    if not isinstance(d, dict) or not all(isinstance(v, list) and len(v) == 3 for v in d.values()):
        raise ValueError(f'page {p[:40]!r} is not a token this read gave - give the `page` of its last answer as it was, or none for the first page')
    return d


def read(store, folder='', since='', until='', who='', words='', page='', per=PER, box='', tid=None) -> dict:
    """One page of the connected mailboxes, newest first: {hits, streams: [{box, folder, first, last, total, more}], next, errors, boxes,
    asked}. `folder`: 'inbox', 'sent', 'all' (the whole mailbox) or one by its name - none: the Inbox and Sent. `since`/`until`: dates
    (YYYY-MM-DD), `until` inclusive. `who`: the other side; `words`: words in the mail. `page`: the `next` of the last answer. `box`: one
    mailbox by its address. `per`: the most hits on a page, shared by the folders and boxes read."""
    from .mailsearch import _day
    lo, hi = _day(since, 'since'), _day(until, 'until')
    if lo and hi and lo > hi: raise ValueError(f'since {lo} is after until {hi}')
    try: per = max(1, min(int(per or PER), PER))
    except (TypeError, ValueError): raise ValueError(f'per {str(per)[:20]!r} is not a number - how many on a page, up to {PER}') from None
    have, want = boxes(store, tid), str(box or '').strip().lower()
    bs = [x for x in have if not want or x[0].lower() == want]
    if want and not bs: raise ValueError(f"no connected mailbox is {_clean(box, 80)} - the connected ones: {', '.join(b for b, _ in have) or 'none'}")
    fs, cur = [folder_of(folder)] if str(folder or '').strip() else list(BOTH), _open(page)
    keys = [(b, c, f) for b, c in bs for f in fs if cur is None or f'{b}|{f}' in cur]
    q = {'who': _clean(who), 'words': _clean(words), 'since': lo, 'until': hi, 'per': -(-per // max(1, len(keys)))}
    out = {'hits': [], 'streams': [], 'errors': [], 'next': '', 'boxes': [b for b, _ in have], 'asked': {**q, 'folders': fs, 'per': per}}
    nxt = {}
    for b, c, f in keys:
        at, done, was = (cur or {}).get(f'{b}|{f}') or ['', 0, None]
        try: got, total, more = (_graph if c['Type'] == 'outlook' else _imap)(store, c, b, f, q, at)
        except Exception as e:
            logger.info(f'mailboxread: {b} {f} not read - {e}'); out['errors'].append(f'{b} {f}: {str(e)[:160]}')
            if at: nxt[f'{b}|{f}'] = [at, done, was]                  # ...kept in the token, so the same page is asked again
            continue
        total = was if total is None else total                         # ...a provider that counts on its first page only
        out['hits'] += got
        out['streams'].append({'box': b, 'folder': f, 'first': done + 1, 'last': done + len(got), 'total': total, 'more': bool(more)})
        if more: nxt[f'{b}|{f}'] = [more, done + len(got), total]
    out['hits'].sort(key=lambda h: h['at'], reverse=True)
    out['next'] = _seal(nxt) if nxt else ''
    return out


def _hit(box, folder, at, frm, to, subject, conv, body, key='') -> dict:
    "`key`: the provider's own id of it (Graph's id, an IMAP uid) - kept under a short id of ours, forty of which fit a page."
    text = ' '.join(str(body or '').split())
    mid = 'b' + hashlib.sha1(f'{box}|{folder}|{key}'.encode()).hexdigest()[:8] if key else ''
    if mid: LISTED[mid] = (box, folder, str(key))
    while len(LISTED) > KEPT: LISTED.pop(next(iter(LISTED)))
    return {'id': mid, 'box': box, 'folder': folder, 'at': at, 'from': frm, 'to': to, 'subject': ' '.join(str(subject or '').split()),
            'conv': conv or '', 'snippet': text[:SNIP] + ('…' if len(text) > SNIP else '')}


def listed(x) -> str:
    "The mailbox id `x` is, as a page gave it ('b3fa91c2b', '[b3fa91c2b]') - '' for anything else. Structure only."
    m = ID.fullmatch(str(x or ''))
    return m.group(1) if m else ''


def message(store, mid, tid=None) -> dict:
    """ONE MAIL OF THE MAILBOX IN FULL, by the id its page gave (`_hit`): {id, when, box, folder, from, to, subject, thread, body} - the whole
    body, read_message pages it (a log mail cut at the saved copy's 20,000 sent its agent to the mailbox's site for the line it searched by). Read-only, of a mailbox the agent on task `tid` may use (boxes). An id no page of this run gave,
    or of a mailbox not its to read, is a ValueError that says so."""
    from .agenttools import refusal
    box, folder, key = LISTED.get(listed(mid)) or ('', '', '')
    c = next((c for b, c in boxes(store, tid) if b == box), None)
    if not c: raise ValueError(refusal(f'{_clean(mid, 40)!r} is no mail a page of {TOOL} listed since Taskuary started', f'{TOOL} lists the mailbox again, each mail with its id'))
    if c['Type'] == 'outlook':
        import requests
        from .channels import GRAPH, _clean as _html, _local, graph_creds, graph_token
        cfg, sec, _ = graph_creds(store, c)
        r = requests.get(f'{GRAPH}/users/{quote(box)}/messages/{quote(key, safe="")}', headers={'Authorization': f'Bearer {graph_token(cfg, sec)}'},
                         params={'$select': SELECT.replace('bodyPreview', 'body,ccRecipients')}, timeout=30)
        r.raise_for_status()
        m = r.json() or {}
        who = lambda k: [(x.get('emailAddress') or {}).get('address') or '' for x in m.get(k) or []]
        return {'id': listed(mid), 'when': str(_local(m.get('sentDateTime') or m.get('receivedDateTime') or ''))[:19], 'box': box, 'folder': folder,
                'from': ((m.get('from') or {}).get('emailAddress') or {}).get('address') or '', 'to': who('toRecipients'), 'cc': who('ccRecipients'),
                'subject': str(m.get('subject') or ''), 'thread': str(m.get('conversationId') or ''),
                'body': _html((m.get('body') or {}).get('content')) or m.get('bodyPreview') or ''}
    from .imapmail import FETCH_BODY, _body_and_attachments, _dec, _hdr_addrs, _login, _quoted, thread_key
    M, _user = _login(c)
    try:
        if M.select(_quoted(_imap_folder(M, folder)), readonly=True)[0] != 'OK': raise ValueError(f'the folder {folder!r} could not be opened')
        typ, parts = M.uid('fetch', key, f'({FETCH_BODY})')
        if typ != 'OK' or not parts or not isinstance(parts[0], (tuple, list)): raise ValueError(f'the mailbox no longer has that mail in {folder}')
        msg = email.message_from_bytes(bytes(parts[0][1]))
        return {'id': listed(mid), 'when': _when(msg), 'box': box, 'folder': folder, 'from': (_hdr_addrs(msg, 'From') or [''])[0], 'to': _hdr_addrs(msg, 'To'),
                'cc': _hdr_addrs(msg, 'Cc'), 'subject': _dec(msg.get('Subject')), 'thread': str(thread_key(msg) or ''), 'body': str(_body_and_attachments(msg)[0] or '')}
    finally:
        try: M.logout()
        except Exception: pass


def _when(msg) -> str:
    try: return email.utils.parsedate_to_datetime(msg.get('Date')).astimezone().strftime('%Y-%m-%d %H:%M:%S')
    except Exception: return ''


def _in_range(at: str, q: dict) -> bool: return (not q['since'] or at[:10] >= q['since']) and (not q['until'] or at[:10] <= q['until'])
def _after(d: str) -> str: return (date.fromisoformat(d) + timedelta(days=1)).isoformat()


def _graph(store, c, box, folder, q, at) -> tuple:
    "(hits, how many there are or None, the next page's cursor or '') of one folder of an Outlook mailbox."
    import requests
    from .channels import GRAPH, _local, graph_creds, graph_token
    cfg, sec, _ = graph_creds(store, c)
    head = {'Authorization': f'Bearer {graph_token(cfg, sec)}'}
    def get(url, params=None):
        r = requests.get(url, headers=head, params=params, timeout=30)
        r.raise_for_status()
        return r.json() or {}
    if at: j = get(GRAPH + at)
    else:
        where = '' if folder == ALL else f'/mailFolders/{_graph_folder(get, GRAPH, box, folder)}'
        params = {'$top': q['per'], '$select': SELECT}
        side = {'sent': 'to', 'inbox': 'from'}.get(folder, 'participants')
        # KQL: Graph's $search takes no $filter, $orderby or $count beside it, so its dates ride in the KQL and are checked here too
        kql = [*([f"{side}:{q['who']}"] if q['who'] else []), *([q['words']] if q['words'] else [])]
        if kql: params['$search'] = '"' + ' AND '.join(kql + [*([f"received>={q['since']}"] if q['since'] else []),
                                                               *([f"received<={q['until']}"] if q['until'] else [])]) + '"'
        else:
            flt = [*([f"receivedDateTime ge {q['since']}T00:00:00Z"] if q['since'] else []), *([f"receivedDateTime lt {_after(q['until'])}T00:00:00Z"] if q['until'] else [])]
            params |= {'$orderby': 'receivedDateTime desc', '$count': 'true', **({'$filter': ' and '.join(flt)} if flt else {})}
        j = get(f'{GRAPH}/users/{quote(box)}{where}/messages', params)
    out = []
    for m in j.get('value') or []:
        when = str(_local(m.get('sentDateTime') or m.get('receivedDateTime') or ''))[:19]
        if not _in_range(when, q): continue
        frm = ((m.get('from') or {}).get('emailAddress') or {}).get('address') or ''
        to = [(x.get('emailAddress') or {}).get('address') or '' for x in m.get('toRecipients') or []]
        out.append(_hit(box, folder, when, frm, to, m.get('subject'), m.get('conversationId'), m.get('bodyPreview'), m.get('id')))
    return out, j.get('@odata.count'), str(j.get('@odata.nextLink') or '').removeprefix(GRAPH)


def _graph_folder(get, graph, box, folder) -> str:
    "A folder's id in Graph's path: a well-known name as it is, any other found by its display name."
    if (w := GRAPH_WELL.get(folder.lower())): return w
    got = get(f'{graph}/users/{quote(box)}/mailFolders', {'$top': 200, '$select': 'id,displayName'}).get('value') or []
    hit = next((f['id'] for f in got if str(f.get('displayName') or '').lower() == folder.lower()), None)
    if not hit: raise ValueError(f"no folder named {folder!r} - its folders: {', '.join(str(f.get('displayName')) for f in got)[:400]}")
    return quote(hit, safe='')


def _imap_folder(M, folder) -> str:
    "A folder's name on this IMAP server: the Inbox, its Sent and its all-mail folder by the server's own flags, any other by its name."
    from .imapmail import _list_line, sent_folder
    if folder == 'inbox': return 'INBOX'
    if folder == 'sent':
        if not (name := sent_folder(M)): raise ValueError('this mailbox shows no Sent folder')
        return name
    typ, data = M.list() if hasattr(M, 'list') else ('NO', [])
    rows = [_list_line(x) for x in (data or [])] if typ == 'OK' else []
    if folder == ALL:
        if (name := next((n for fl, n in rows if '\\All' in fl), '')): return name
        raise ValueError('this mailbox has no folder of all its mail over IMAP - read inbox and sent, or a folder by its name')
    return next((n for _, n in rows if n.lower() == folder.lower()), folder)


def _imap(store, c, box, folder, q, at) -> tuple:
    "(hits, how many there are, the next page's cursor or '') of one folder of an IMAP or Gmail mailbox."
    from .imapmail import FETCH_BODY, _body_and_attachments, _dec, _hdr_addrs, _login, _quoted, thread_key
    M, _user = _login(c)
    try:
        name = _imap_folder(M, folder)
        typ, _ = M.select(_quoted(name), readonly=True)
        if typ != 'OK': raise ValueError(f'the folder {name!r} could not be opened')
        d = lambda s: date.fromisoformat(s).strftime('%d-%b-%Y')
        side = {'sent': 'TO', 'inbox': 'FROM'}.get(folder)
        who = _quoted(q['who'], False) if q['who'] else ''
        crit = [*([f"SINCE {d(q['since'])}"] if q['since'] else []), *([f"BEFORE {d(_after(q['until']))}"] if q['until'] else []),
                *([f'{side} {who}' if side else f'OR FROM {who} TO {who}'] if who else []), *([f"TEXT {_quoted(q['words'], False)}"] if q['words'] else [])]
        typ, data = M.uid('search', None, f"({' '.join(crit)})" if crit else 'ALL')
        if typ != 'OK': raise ValueError(f'the search of {name!r} was refused')
        uids = (data[0] or b'').split()[::-1]                     # newest first
        start = int(at or 0)
        out = []
        for uid in uids[start:start + q['per']]:
            uid = uid.decode() if isinstance(uid, bytes) else str(uid)
            typ, parts = M.uid('fetch', uid, f'({FETCH_BODY})')
            if typ != 'OK' or not parts or not isinstance(parts[0], (tuple, list)): continue
            msg = email.message_from_bytes(bytes(parts[0][1]))
            out.append(_hit(box, folder, _when(msg), (_hdr_addrs(msg, 'From') or [''])[0], _hdr_addrs(msg, 'To'), _dec(msg.get('Subject')),
                            str(thread_key(msg) or ''), _body_and_attachments(msg)[0], uid))
        end = start + q['per']
        return out, len(uids), str(end) if end < len(uids) else ''
    finally:
        try: M.logout()
        except Exception: pass


def line(h: dict) -> str:
    "One hit in one line: its id, when, its folder, who wrote whom, the subject and its first words."
    mine = h['folder'] == 'sent' or str(h['from']).lower() == str(h['box']).lower()
    who = f"the owner wrote to {', '.join(h['to'][:2]) or 'someone'}" if mine else f"from {h['from'] or '?'}"
    return f"- mailbox {'[' + h['id'] + '] ' if h.get('id') else ''}{h['at'][:16]} [{h['folder']}] {who}: \"{h['subject'][:SHOWN[0]]}\" - {h['snippet'][:SHOWN[1]]}"


def says(r: dict) -> str:
    """A page as every reader reads it: what was asked, each folder's count and whether more remain, what could not be read and why, the
    token that reads on - then the hits, newest first."""
    from . import words
    if not r['boxes']: return f"No mailbox is connected for Taskuary to read. Connecting one: {words.link('mail')}."
    a = r['asked']
    asked = (f"{' and '.join(a['folders'])}, {a['since'] or 'from the first'} to {a['until'] or 'today'}"
             + (f", the other side {a['who']}" if a['who'] else '') + (f", words {a['words']}" if a['words'] else ''))
    def count(s):
        n = s['last'] - s['first'] + 1
        of = f" of {s['total']:,}" if isinstance(s['total'], int) else ''
        got = f"messages {s['first']:,}-{s['last']:,}{of}" if n > 0 else 'no message' + (f" past the first {s['first'] - 1:,}" if s['first'] > 1 else '') + f'{of} on this page'
        return f"- {s['box']} {s['folder']}: {got} - {'more remain' if s['more'] else 'that is all'}"
    head = [f'Read from the mailbox itself ({asked}):', *map(count, r['streams']), *(f'- not read: {e}' for e in r['errors'])]
    if r['next']: head.append(f"Next page: the same fields with page \"{r['next']}\".")
    return '\n'.join(head + ([''] + [line(h) for h in r['hits']] if r['hits'] else []))
