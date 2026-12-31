"""The funnel's other end: answering the person who asked.

Everything else here decides - triage routes, the agent works, you approve - and until now
the answer never left the machine. Sending closes the loop, on the same channel the request
arrived on: an email replies IN ITS THREAD (so it lands under the original, not as a fresh
mail nobody connects), a chat answers in the chat.

Nothing sends itself. Every call here is behind a human verdict or an explicit hand-off.
"""
import base64, hashlib, json, mimetypes, re, smtplib
from pathlib import Path

import requests
from loguru import logger

from .timewords import plural
from . import redact, words
from .inboxes import TYPES as INBOXES, REPLY as INBOX_REPLY, NAMES as INBOX_NAMES

GRAPH = 'https://graph.microsoft.com/v1.0'


class UncertainDelivery(RuntimeError):
    """The provider did not establish whether the send was accepted."""


class Fixable(RuntimeError):
    """A failure the owner can fix, carrying the place that fixes it: `fix` is {label, href}, the href one of the app's
    own links (canvasLinks.js), and every surface puts it on the action row as a button. A sentence that said
    "add one under Connections" with nothing to press left the owner to find it (the walk click-through, 2026-10-17)."""
    def __init__(self, msg, label, href): super().__init__(msg); self.fix = {'label': label, 'href': href}

def fix_of(e, channel: str = '') -> dict | None: return getattr(e, 'fix', None) or auth_fix(e, channel)
# A REFUSED SIGN-IN is fixed by signing in again, never by sending again: an SMTP 535 or a Graph 401/403 left the Advisor
# advising Send, with no button to the mailbox (error sweep, 2026-10-18)
_AUTH = re.compile(r'\((401|403)\)|\b535\b|authentication (unsuccessful|failed)|AADSTS\d+|token (has )?expired', re.I)
def auth_fix(e, channel: str = '') -> dict | None:
    # ...and a sign-in the app itself found lapsed or refused, by the card's own rule (a Gmail Send with a lapsed Google sign-in offered Try again)
    # - on the channel it was refused on: a chat bridge's 401 opened the mailboxes (the real-AI walk, 2026-12-08)
    from .connectorcatalog import lapsed
    s, ch = str(e), str(channel or 'email').lower()
    if not (isinstance(e, smtplib.SMTPAuthenticationError) or _AUTH.search(s) or lapsed(s)): return None
    return {'label': 'Sign in again', 'href': MAIL[1] if ch == 'email' else f'#connector={ch}'}
MAIL = ('Connect a mailbox', words.href('mail'))          # the places, by their one link (words.json)
# ENVELOPES THAT ARE NOT MAIL: an invoice Zoho sends and a calendar answer (calwrite.py) leave by their own provider - no reply
# channel, no redraft, no mailbox receipt to check
OWN_ROAD = ('zoho_invoice', 'calendar')
REPLIES = ('Turn replies on', words.href('replies'))


def _source_connector_id(store, channel, address):
    """The instance owning a source address/chat. Replies must leave through the same account
    they arrived through when several connectors share a type."""
    src = next((s for s in store.list_sources(active_only=False)
                if s.get('Channel') == channel and str(s.get('Address') or '') == str(address or '')
                and s.get('ConnectorId')), None)
    return src.get('ConnectorId') if src else None


def _graph_token(store, kind='outlook', connector_id=None, scope=''):
    from .channels import graph_creds, graph_token
    c = store.get_connector(int(connector_id), with_secret=True) if connector_id else \
        store.get_connector_by_type(kind, with_secret=True)
    if c and c.get('Type') != kind: c = None
    if not c or not c.get('Active'): raise Fixable(f'the {kind} connection is not set up', f'Set up {kind}', f'#connector={kind}')
    cfg, sec, _ = graph_creds(store, c)
    return graph_token(cfg, sec, scope)


def _mailbox(store, msg=None):
    """Which mailbox sends. The one the message arrived in, else the first email source."""
    if msg and msg.get('SourceName') and '@' in (msg['SourceName'] or ''): return msg['SourceName']
    # Graph sends this, so an Outlook card's own mailbox: the first email source could be an IMAP card's, which no Outlook
    # sign-in can send as - and with two Outlook cards, its connector is the one that owns the address (_source_connector_id)
    graph = {c['ConnectorId'] for c in store.connectors_by_type('outlook') if c.get('Active')}
    srcs = [s for s in store.list_sources() if s['Channel'] == 'email']
    src = next((s for s in srcs if s.get('ConnectorId') in graph), None) or next(iter(srcs), None)
    if not src: raise Fixable('no mailbox is connected to send from', *MAIL)
    return src['Address']


def addrs(xs) -> list:
    """The addresses in a list, deduplicated, order kept. Anything without an @ is not one."""
    seen, out = set(), []
    for x in xs or []:
        a = str(x or '').strip()
        if '@' in a and a.lower() not in seen: seen.add(a.lower()); out.append(a)
    return out


ATTACH_MAX = 25 * 1024 * 1024        # what Exchange accepts on one message; refuse before sending, not during
GRAPH_INLINE = 3 * 1024 * 1024       # over this Graph wants an upload session rather than base64 in the body
UPLOAD_CHUNK = 5 * 320 * 1024        # Graph requires a multiple of 320 KiB


def read_attachments(items) -> list:
    """The files a reply is CARRYING, read off disk before anything is sent.

    A draft that says "attached are the files" and goes out with none is the failure this exists to
    stop (the owner, 2026-09-14), so everything that can go wrong - a path that moved, a file too big
    for the mailbox - fails HERE, with the draft still unsent and the reason in the owner's words.

    `items` are the envelope's own records: {'name', 'path'}. Returns the same with 'size', 'type'
    and the bytes read."""
    out, total = [], 0
    for it in (items or []):
        path = Path(str((it or {}).get('path') or ''))
        name = str((it or {}).get('name') or path.name or 'attachment')
        if not path.is_file(): raise RuntimeError(f'the file "{name}" is no longer where it was put ({path})')
        data = path.read_bytes()
        # ...and the file that was attached, by its content (verdicts.attach keeps it): one written over since is not what the card showed
        if (it or {}).get('sha256') and hashlib.sha256(data).hexdigest() != it['sha256']:
            raise RuntimeError(f'the file "{name}" changed after it was attached, so nothing was sent - take it off and attach it again')
        from . import handsign
        data = handsign.at_press(data)              # ...a form a task filled carries his signature from here on, and only here (handsign.due)
        total += len(data)
        if total > ATTACH_MAX:
            raise RuntimeError(f'these files come to more than {ATTACH_MAX // (1024 * 1024)}MB, which no mailbox will accept - '
                               'send a link to them instead')
        out.append({'name': name, 'path': str(path), 'size': len(data), 'bytes': data,
                    'type': mimetypes.guess_type(name)[0] or 'application/octet-stream'})
    return out


def _graph_said(r) -> str:
    """What Graph said when it refused, in its own words - its error's message, never the JSON envelope around it (the task read
    'graph could not attach x (413): {"error":{"code":...'). The raw text when it sent no JSON."""
    try: e = (r.json() or {}).get('error') or {}
    except Exception: e = {}
    said = (e.get('message') or e.get('code')) if isinstance(e, dict) else None
    return str(said or getattr(r, 'text', '') or '')[:300]


def _attach_to_draft(hdr: dict, box: str, draft_id: str, f: dict):
    """One file onto a draft message: in the request when it is small, through an upload session
    when it is not. 3.3MB of payroll workbooks is exactly the size that needs the second road."""
    if f['size'] <= GRAPH_INLINE:
        r = requests.post(f'{GRAPH}/users/{box}/messages/{draft_id}/attachments', headers=hdr, timeout=120,
                          data=json.dumps({'@odata.type': '#microsoft.graph.fileAttachment', 'name': f['name'],
                                           'contentType': f['type'],
                                           'contentBytes': base64.b64encode(f['bytes']).decode('ascii')}))
        if r.status_code >= 300: raise RuntimeError(f'graph could not attach {f["name"]} ({r.status_code}): {_graph_said(r)}')
        return
    r = requests.post(f'{GRAPH}/users/{box}/messages/{draft_id}/attachments/createUploadSession', headers=hdr, timeout=60,
                      data=json.dumps({'AttachmentItem': {'attachmentType': 'file', 'name': f['name'], 'size': f['size']}}))
    if r.status_code >= 300: raise RuntimeError(f'graph refused an upload for {f["name"]} ({r.status_code}): {_graph_said(r)}')
    url = r.json().get('uploadUrl')
    if not url: raise RuntimeError(f'graph gave no upload url for {f["name"]}')
    for start in range(0, f['size'], UPLOAD_CHUNK):
        chunk = f['bytes'][start:start + UPLOAD_CHUNK]
        end = start + len(chunk) - 1
        # the upload url is pre-authorised: sending our token to it is what makes Graph reject the chunk
        rr = requests.put(url, data=chunk, timeout=300,
                          headers={'Content-Length': str(len(chunk)),
                                   'Content-Range': f'bytes {start}-{end}/{f["size"]}'})
        if rr.status_code >= 300:
            raise RuntimeError(f'uploading {f["name"]} failed at {start} ({rr.status_code}): {_graph_said(rr)}')


class NotSent(RuntimeError):
    "A mail that failed before the step that sends it - its draft or a file going up: nothing went, whatever cut it."


def _rcpts_of(xs) -> list: return [{'emailAddress': {'address': a}} for a in xs]


def _send_with_files(hdr: dict, box: str, to: list, cc: list, subject: str, body: str,
                     reply_to_graph_id: str, files: list, html: str = None, bcc: list = (), retitle: bool = False) -> dict:
    """A mail that carries files is composed as a DRAFT and then sent.

    Graph's one-shot /reply and /sendMail take a body and nothing else, so anything with an
    attachment has to exist as a message first. A reply keeps its thread by starting from
    createReply - whose draft already holds the quoted original, which our text goes above, exactly
    where the one-shot road puts it.

    A CONNECTION DROPPED BEFORE THE SEND IS TRIED ONCE MORE, FROM A NEW DRAFT (2026-12-29: a 12 MB zip's upload lost its connection and
    the card read "delivery unknown"): nothing went, so nothing can go twice. Only the send step's own lost answer is unknown."""
    drops = (requests.exceptions.ConnectionError, requests.exceptions.Timeout)
    compose = lambda: _compose_draft(hdr, box, to, cc, subject, body, reply_to_graph_id, files, html, bcc, retitle)
    try:
        try: did = compose()
        except drops as e: logger.info(f'a mail with files lost its connection before it was sent, tried once more: {type(e).__name__}'); did = compose()
    except GoneAtSource: raise
    except drops as e: raise NotSent('the connection to Outlook dropped while the email and its files were going up') from e
    except Exception as e: raise NotSent(str(e)) from e
    r = requests.post(f'{GRAPH}/users/{box}/messages/{did}/send', headers=hdr, timeout=120)
    if r.status_code >= 300:
        error = UncertainDelivery if r.status_code >= 500 else RuntimeError
        raise error(f'graph sendMail failed ({r.status_code}): {_graph_said(r)}')
    return {'channel': 'email', 'to': to, 'cc': cc, 'bcc': list(bcc), 'mailbox': box, 'threaded': bool(reply_to_graph_id),
            'attached': [f['name'] for f in files]}


def _compose_draft(hdr, box, to, cc, subject, body, reply_to_graph_id, files, html, bcc, retitle) -> str:
    "The mail as a draft in the mailbox, its files on it, not sent -> its id. One that fails leaves no draft behind."
    import html as _html
    did, said = None, html or _html.escape(body).replace(chr(10), '<br>')
    try:
        if reply_to_graph_id:
            r = requests.post(f'{GRAPH}/users/{box}/messages/{reply_to_graph_id}/createReply', headers=hdr, timeout=30, data='{}')
            if r.status_code >= 300: raise (GoneAtSource if r.status_code == 404 else RuntimeError)(f'graph could not open a reply ({r.status_code}): {_graph_said(r)}')
            draft = r.json() or {}
            did = draft.get('id')
            quoted = ((draft.get('body') or {}).get('content') or '')
            patch = {'body': {'contentType': 'HTML', 'content': said + quoted}}
            if to: patch['toRecipients'] = _rcpts_of(to)
            if cc: patch['ccRecipients'] = _rcpts_of(cc)
            if bcc: patch['bccRecipients'] = _rcpts_of(bcc)
            if retitle and subject: patch['subject'] = subject
            r = requests.patch(f'{GRAPH}/users/{box}/messages/{did}', headers=hdr, timeout=30, data=json.dumps(patch))
        else:
            msg = {'subject': subject or '(no subject)', 'body': {'contentType': 'HTML', 'content': said}, 'toRecipients': _rcpts_of(to)}
            if cc: msg['ccRecipients'] = _rcpts_of(cc)
            if bcc: msg['bccRecipients'] = _rcpts_of(bcc)
            r = requests.post(f'{GRAPH}/users/{box}/messages', headers=hdr, timeout=30, data=json.dumps(msg))
            did = (r.json() or {}).get('id') if r.status_code < 300 else None
        if r.status_code >= 300: raise RuntimeError(f'graph could not compose the mail ({r.status_code}): {_graph_said(r)}')
        if not did: raise RuntimeError('graph composed no draft to attach to')
        for f in files: _attach_to_draft(hdr, box, did, f)
        return did
    except Exception:
        # ...and the half-made draft goes back: left in the owner's Drafts, every Try again added one more beside it
        if did:
            try: requests.delete(f'{GRAPH}/users/{box}/messages/{did}', headers=hdr, timeout=30)
            except Exception as e: logger.warning(f'the unsent draft {did} was not taken back: {e}')
        raise


def send_email(store, to: list, subject: str, body: str, reply_to_graph_id: str = None, mailbox: str = None,
               connector_id=None, cc: list = None, attachments: list = None, html: str = None, bcc: list = None, retitle: bool = False,
               thread: dict = None) -> dict:
    """Reply in thread when we know the Graph message id, otherwise a new mail. Plain text:
    these are answers from a person, not marketing.

    `cc` is looping somebody in - the owner adding a colleague to their own answer, in the open
    where the sender can see it. It rides the same approval and the same audit line as the reply
    itself, because it IS the reply: one send, one record of who received it.

    `html`: a shared result or animated signature rendered from the approved text."""
    box = mailbox or _mailbox(store)
    connector_id = connector_id or _source_connector_id(store, 'email', box)
    tok = _graph_token(store, connector_id=connector_id)
    to, cc, bcc = addrs(to), addrs(cc), addrs(bcc)       # `bcc`: copied out of sight - one road with To and CC (the owner, 2026-11-08)
    if not to and not reply_to_graph_id: raise RuntimeError('no recipient')
    hdr = {'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'}
    files = read_attachments(attachments)
    # ...a reply whose mail was MOVED in the mailbox (filed, deleted to Deleted Items, archived when its task closed) - a move gives a mail a
    # new Graph id, and /reply answered 404 on every Send and every Try again. `thread` ({conv, sent, from}) finds it again, and it is answered
    # there; nothing was sent on the 404, so asking once more sends once
    try: return _graph_send(hdr, box, to, cc, bcc, subject, body, reply_to_graph_id, files, html, retitle)
    except GoneAtSource:
        moved = _moved_id(hdr, box, thread)
        if not moved: raise GoneAtSource(GONE) from None
        return _graph_send(hdr, box, to, cc, bcc, subject, body, moved, files, html, retitle)


GONE = ("the mail this answers is not in the mailbox any more - it was deleted there, so the reply cannot go on its thread. Nothing was "
        "sent; write to them as a new email instead")
class GoneAtSource(RuntimeError):
    "Graph has no mail at the id a reply answers (404): moved or deleted in the mailbox since it came in."


def _moved_id(hdr: dict, box: str, thread: dict | None) -> str | None:
    """The id the answered mail has now: on its conversation, the one that came at the same second from the same sender. None when none is."""
    from .channels import _local
    conv = str((thread or {}).get('conv') or '')
    if not conv: return None
    try:
        r = requests.get(f'{GRAPH}/users/{box}/messages', headers=hdr, timeout=30,
                         params={'$filter': f"conversationId eq '{conv.replace(chr(39), chr(39) * 2)}'",
                                 '$select': 'id,receivedDateTime,from', '$top': 100})
        if r.status_code >= 300: return None
        rows = r.json().get('value') or []
    except (requests.RequestException, ValueError): return None
    who = str(thread.get('from') or '').lower()
    return next((m['id'] for m in rows if _local(str(m.get('receivedDateTime') or '')) == str(thread.get('sent') or '')
                 and str(((m.get('from') or {}).get('emailAddress') or {}).get('address') or '').lower() == who), None)


def _graph_send(hdr: dict, box: str, to: list, cc: list, bcc: list, subject: str, body: str, reply_to_graph_id, files: list, html, retitle) -> dict:
    if files: return _send_with_files(hdr, box, to, cc, subject, body, reply_to_graph_id, files, html=html, bcc=bcc, retitle=retitle)
    if reply_to_graph_id:
        # Graph reads the reply `comment` as HTML, so plain-text newlines collapse into one long
        # line - greeting, body and signature all jammed together. Escape and give the breaks back.
        import html as _html
        comment = html or _html.escape(body).replace(chr(10), '<br>')
        # a reply with NO message object keeps Graph's own recipients; the moment we send one it
        # replaces them, so `to` has to go back in whenever there is a cc to add
        m = {}
        if to: m['toRecipients'] = [{'emailAddress': {'address': a}} for a in to]
        if cc: m['ccRecipients'] = [{'emailAddress': {'address': a}} for a in cc]
        if bcc: m['bccRecipients'] = _rcpts_of(bcc)
        if retitle and subject: m['subject'] = subject          # a reply keeps Graph's own "RE:" unless the owner changed it
        r = requests.post(f'{GRAPH}/users/{box}/messages/{reply_to_graph_id}/reply', headers=hdr, timeout=30,
                          data=json.dumps({'message': m, 'comment': comment}))
    else:
        r = requests.post(f'{GRAPH}/users/{box}/sendMail', headers=hdr, timeout=30,
                          data=json.dumps({'message': {'subject': subject or '(no subject)',
                                                       'body': {'contentType': 'HTML', 'content': html} if html else {'contentType': 'Text', 'content': body},
                                                       'toRecipients': [{'emailAddress': {'address': a}} for a in to],
                                                       **({'ccRecipients': [{'emailAddress': {'address': a}} for a in cc]} if cc else {}),
                                                       **({'bccRecipients': _rcpts_of(bcc)} if bcc else {})},
                                           'saveToSentItems': True}))
    if r.status_code >= 300:
        error = UncertainDelivery if r.status_code >= 500 else GoneAtSource if reply_to_graph_id and r.status_code == 404 else RuntimeError
        raise error(f'graph sendMail failed ({r.status_code}): {_graph_said(r)}')
    return {'channel': 'email', 'to': to, 'cc': cc, 'bcc': bcc, 'mailbox': box, 'threaded': bool(reply_to_graph_id)}


def send_teams(store, chat_id: str, body: str, connector_id=None, want_id: bool = False, quote: str = None) -> dict:
    """Post into a chat. App-only posting needs ChatMessage.Send on the app registration,
    which reading does NOT include - say so plainly rather than failing with a 403 blob.
    `quote`: the Graph id of the line this answers - the post goes as Teams' own quoted reply to it (replyWithQuote)."""
    # a personal account's chat (teams.live.com) has no API: the card's browser types it, on this - the owner's - Send (teamsweb.py)
    from . import teamsweb
    if teamsweb.is_live(chat_id): return teamsweb.send(store, chat_id, body, connector_id)
    # the card that owns the chat, and only a person's sign-in: an app's token is refused every time (NO_SENDER)
    c = store.get_connector(int(connector_id)) if connector_id else \
        next((x for x in store.connectors_by_type('teams') if as_person(store, x) and not teamsweb.personal(x)), None)
    if c and c.get('Active') and not as_person(store, c): raise RuntimeError(NO_SENDER['teams'])
    tok = _graph_token(store, 'teams', c and c['ConnectorId'])
    # a PERSON picked from the people search (an address, not a '19:' chat id) is their 1:1 chat - the one there is, or a new one
    if not str(chat_id).startswith('19:') and '@' in str(chat_id): chat_id = one_on_one(tok, str(chat_id))
    def post(path, m): return requests.post(f'{GRAPH}/chats/{chat_id}/messages{path}', timeout=30, data=json.dumps(m),
                                            headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'})
    said = {'body': {'contentType': 'text', 'content': body}}
    # a REPLY to the very line it answers, as WhatsApp's are: two answers in one chat each say which message they are for.
    # Graph builds the quote itself (https://learn.microsoft.com/graph/api/chatmessage-replywithquote); a quote it will not
    # make - the line deleted, a cloud without the action - still lets the words go, plain, rather than fail the Send
    r = post('/replyWithQuote', {'messageIds': [str(quote)], 'replyMessage': said}) if quote else None
    if r is not None and r.status_code in (400, 404, 405, 501):
        logger.info(f'teams: the reply goes unquoted - Graph would not quote message {quote} ({r.status_code}): {_graph_said(r)}')
        r = None
    quoted = r is not None
    if r is None: r = post('', said)
    if r.status_code in (401, 403):
        # Graph explains itself and we used to throw that away, so a chat that CANNOT be posted to
        # (someone outside the tenant is in it) read as a permission you had forgotten to grant.
        try: said = str(((r.json() or {}).get('error') or {}).get('message') or '')
        except ValueError: said = r.text[:300]
        low = said.lower()
        if any(w in low for w in ('federat', 'external', 'guest', 'cross-tenant', 'crosstenant')):
            why = ('someone outside your tenant is in this chat, and Graph does not let an app post into '
                   'a federated chat at all - no permission changes that. Reply by email instead.')
        else:
            why = ('Microsoft Graph does not let an app post into a chat - there is no application permission for it '
                   '(ChatMessage.Send belongs to a personal sign-in, not to an app). Answer it in Teams.')
        raise RuntimeError(f'Teams refused the post ({r.status_code}): {why}'
                           + (f' Graph said: "{said[:200]}"' if said else ''))
    if r.status_code >= 300:
        raise RuntimeError(f'graph chat post failed ({r.status_code}): {r.text[:300]}')
    out = {'channel': 'teams', 'chat': chat_id, **({'quoted': quoted} if quote else {})}
    if not want_id: return out
    try: mid = (r.json() or {}).get('id')            # the post's own id: a bound chat reads it back as the owner's line (agentchannels)
    except ValueError: mid = None
    return {**out, 'id': mid}


def _user_id(tok: str, who: str) -> str:
    "An organisation user's object id from their sign-in name, else their mail address ('' when the directory knows neither)."
    h = {'Authorization': f'Bearer {tok}'}
    from urllib.parse import quote
    r = requests.get(f'{GRAPH}/users/{quote(who)}', headers=h, params={'$select': 'id'}, timeout=20)
    if r.status_code == 200: return (r.json() or {}).get('id') or ''
    r = requests.get(f'{GRAPH}/users', headers=h, timeout=20, params={'$filter': f"mail eq '{who.replace(chr(39), chr(39) * 2)}'", '$select': 'id'})
    return next((u.get('id') for u in (r.json() or {}).get('value') or [] if u.get('id')), '') if r.status_code == 200 else ''


def one_on_one(tok: str, who: str) -> str:
    """The id of the owner's 1:1 Teams chat with `who`. Graph hands back the one that exists, or opens it (Chat.ReadWrite covers
    both) - the people search offers the organisation's people, not only the chats already seen here."""
    them = _user_id(tok, who)
    if not them: raise RuntimeError(f'Teams does not know {who} in your organisation - pick one of your existing chats, or send an email')
    me = requests.get(f'{GRAPH}/me', headers={'Authorization': f'Bearer {tok}'}, params={'$select': 'id'}, timeout=20)
    mid = (me.json() or {}).get('id') if me.status_code == 200 else ''
    if not mid: raise RuntimeError(f'Teams did not say who is signed in ({me.status_code}) - try again in a minute')
    m = lambda i: {'@odata.type': '#microsoft.graph.aadUserConversationMember', 'roles': ['owner'], 'user@odata.bind': f"{GRAPH}/users('{i}')"}
    r = requests.post(f'{GRAPH}/chats', timeout=30, headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'},
                      data=json.dumps({'chatType': 'oneOnOne', 'members': [m(mid), m(them)]}))
    if r.status_code >= 300: raise RuntimeError(f'Teams would not open a chat with {who} ({r.status_code}): {_graph_said(r)}')
    return r.json()['id']


# Which channels Taskuary DRAFTS AND SENDS replies on. One answer, asked by everything:
# triage (should this become a reply task?), the agent wrap-up (is there a reply to draft?),
# and the Review buttons (can Approve actually send?). Before this, each decided for itself
# and they disagreed - a github task with replies off closed with no draft while the UI
# still promised one.
#
# 'report' and the trackers never carry a REPLY: Sentry is read-only by design, and what goes
# back to Jira, Monday or Linear is a comment or a move the owner approves (trackers.py, 2026-10-25),
# never a reply drafted to the item's reporter. github is gated on its own card switch (a public comment is the
# owner's call). Everything else is the owner's setting.
# The four chat servers that behave like Discord. Named here, not imported, so outbound stays
# free of chatservers until a message actually goes to one.
CHAT_SERVERS = ('mattermost', 'rocketchat', 'matrix', 'google_chat')
SENDABLE = ('email', 'teams', 'slack', 'telegram', 'whatsapp', 'imessage', 'discord', 'github',
            'mattermost', 'rocketchat', 'matrix', 'google_chat')
# 'own' and 'assistant' are rows TASKUARY WROTE: work you started here, a note to yourself, a
# meeting prep, the assistant speaking up. Nobody sent them, so there is nobody to answer - and
# without them here a prep task closing drafted a reply, signed it in the owner's name, and put
# it on the task addressed to no one at all.
NEVER = {'report', 'own', 'assistant', 'jira', 'asana', 'monday', 'clickup', 'todoist', 'gitlab',
         'azdo', 'linear', 'trello', 'notion', 'sentry', 'pagerduty', 'aws', 'azure', 'meeting', *(set(INBOXES) - set(INBOX_REPLY))}
# THE SOURCES THAT ANSWER ON THEIR OWN THREAD (inboxes.REPLY - a ticket's comment, a chat's message, a text back): each card's own Replies
# switch decides, never Settings → Replies - one card, one switch, the way GitHub's 'Reply to issue/PR authors' sits on its card
def _inbox_off(store, ch) -> bool:
    from .inboxes import replies_ok
    return ch in INBOX_REPLY and not replies_ok(store, ch)
# READ HERE, ANSWERED THERE: a channel Taskuary reads but has no sender for. Slack sat in SENDABLE and the default reply
# switch, so its Send was offered, approved - and every one ended "slack messages are read-only here" (2026-09-29 audit).
# The draft is still written (the words are worth having); the button says where to send them.
# ...and Teams, read with the app registration (Chat.Read.All): Graph lets an APP read chats but never post into one -
# its only application permission for that is Teamwork.Migrate.All, an import. Every Teams reply on record came back 403
# (nine of nine), and the error sent the owner to grant an application permission that does not exist.
NO_SENDER = {'slack': 'Slack replies are not wired up yet - copy the draft and answer it in Slack',
             'teams': 'Teams does not let an app post into a chat - copy the draft and answer it in Teams'}


def as_person(store, c) -> bool:
    """Does this Teams card read as a person - its own Microsoft sign-in, or the same account's Outlook sign-in?"""
    from .channels import graph_creds
    full = store.get_connector(c['ConnectorId'], with_secret=True) if c and c.get('Active') else None
    if not full: return False
    from . import teamsweb
    if teamsweb.personal(full): return True          # Teams free: the owner's own browser sign-in, so it posts as them
    cfg, sec, _ = graph_creds(store, full)
    return bool(sec) and cfg.get('auth') == 'user'

def no_sender(store, ch) -> str:
    """NO_SENDER's sentence for this channel, or '' where a road out exists after all: a Teams card signed in as a person
    (its own Microsoft sign-in, MsSignIn) posts into that person's chats as them - only an APP may not."""
    if ch == 'teams' and any(as_person(store, c) for c in store.connectors_by_type('teams')): return ''
    # ...and Slack once a card is connected: its token posts with chat.postMessage (the owner, 2026-11-05: "fix slack reply")
    if ch == 'slack' and _slack_card(store): return ''
    return NO_SENDER.get(ch, '')


def _slack_card(store, connector_id=None):
    """The connected Slack card a reply leaves through: the one that owns the chat, else the first active one with a token."""
    c = store.get_connector(int(connector_id), with_secret=True) if connector_id else \
        next((store.get_connector(x['ConnectorId'], with_secret=True) for x in store.connectors_by_type('slack') if x.get('Active')), None)
    return c if c and c.get('Type') == 'slack' and c.get('Active') and c.get('Secret') else None


# Slack's own words for a token that cannot post here, said as what to do about it
SLACK_WHY = {'missing_scope': "the Slack token cannot post - add the chat:write scope to the Slack app and reinstall it",
             'not_in_channel': "the Slack app is not in this channel - invite it (/invite @your-app) and send again",
             'channel_not_found': "Slack cannot find this conversation for this token - it may be private to someone else",
             'is_archived': "this Slack channel is archived", 'restricted_action': "this workspace does not let the app post here"}

def send_slack(store, channel: str, body: str, connector_id=None, thread_ts: str = None) -> dict:
    """Post into a Slack conversation, in the message's thread when one is named. A user token (xoxp) posts as the owner; a bot
    token (xoxb) posts as the app - Slack decides that, not us."""
    from .channels import _slack
    c = _slack_card(store, connector_id)
    if not c: raise Fixable('no Slack connection is set up to answer from', 'Connect Slack', words.href('connections'))
    try: j = _slack(c['Secret'], 'chat.postMessage', post=True, channel=channel, text=body, **({'thread_ts': thread_ts} if thread_ts else {}))
    except RuntimeError as e:
        code = str(e).rsplit(': ', 1)[-1]
        raise RuntimeError(SLACK_WHY.get(code) or str(e)) from e
    return {'channel': 'slack', 'chat': channel, 'ts': j.get('ts'), 'threaded': bool(thread_ts)}


def reply_channels(store) -> set:
    """The channels the owner has replies switched ON for (Settings → Replies)."""
    raw = store.get_setting('reply_channels')
    if raw is None: return set(SENDABLE)
    return {c.strip() for c in str(raw).split(',') if c.strip()}


def send_probe(store, channel, mailbox: str = None) -> str:
    """Why a reply could NOT leave even with replies switched on - answered from what is already on the
    cards, before any send is tried (PW-143): an IMAP mailbox with no SMTP host, a Microsoft sign-in that
    never granted Mail.Send. '' when at least one sending card is not known to be blocked, which includes
    having no card at all - "nothing is connected" is a different sentence, said elsewhere.

    A missing permission is cheap to see and expensive to discover from a bounced send, so the surfaces
    hide Send with this reason. Drafting and reading never consult it."""
    if (channel or '').lower() != 'email': return ''
    from .imapmail import HOSTS, _hosts
    def _cfg(c):
        try: return json.loads(c.get('ConfigJson') or '{}')
        except ValueError: return {}
    kind = lambda c: str(c.get('Type') or '').lower()
    from .readonce import connectors
    cards = [c for c in connectors(store) if c.get('Active') and kind(c) in ('outlook', 'imap', *HOSTS)]
    if mailbox:
        mine = [c for c in cards if str(_cfg(c).get('address') or _cfg(c).get('account') or '').lower() == str(mailbox).lower()]
        cards = mine or cards
    # ...and with no mailbox named (a new outbound mail), the card send_out WILL use: Outlook whenever one is active. Any
    # sending card passed the probe, so a sign-in without Mail.Send beside an IMAP card showed Send - and 403'd (2026-09-29)
    elif any(kind(c) == 'outlook' for c in cards): cards = [c for c in cards if kind(c) == 'outlook']
    why = []
    for c in cards:
        cfg = _cfg(c); who = cfg.get('address') or cfg.get('account') or c.get('Name') or kind(c)
        granted = str(cfg.get('granted_scope') or '')
        # an older sign-in recorded no scopes: unknown is not "missing", so it is left alone
        if kind(c) == 'outlook' and granted and 'Mail.Send' not in granted:
            why.append(f'the Microsoft sign-in for {who} did not grant Mail.Send - sign in again on the Outlook card')
        elif kind(c) != 'outlook' and not _hosts(c)[1]:
            why.append(f'no SMTP host is configured for {who} (its card)')
        else: return ''                          # one card that can send is enough
    return '; '.join(why)


def can_reply(store, channel) -> bool:
    """May a reply be drafted and sent on this channel at all?

    The setting is a switch over the channels it LISTS, not a whitelist over everything -
    anything else (an item pushed in over /api/ingest/push, a channel added by a future
    connector) stays replyable, because silently refusing to answer an unrecognised channel
    is the worse failure. Only NEVER is absolute."""
    ch = (channel or '').lower()
    if not ch or ch in NEVER or no_sender(store, ch): return False
    if ch in SENDABLE and ch not in reply_channels(store): return False
    if _inbox_off(store, ch): return False
    if ch == 'email' and send_probe(store, ch): return False
    return True


def send_block(store, channel) -> str:
    """WHY a reply cannot leave on this channel, in the owner's words - '' when it can. The one
    sentence every surface shows beside a draft instead of a send button (PW-044); can_reply
    stays the decision, this is only its explanation."""
    ch = (channel or '').lower()
    if not ch: return 'this message has no channel to reply on'
    if ch in NEVER: return f'{ch} items cannot be replied to from here'
    if _inbox_off(store, ch): return f"replies are off for {INBOX_NAMES[ch]} (the Replies switch on its card)"
    if ch in SENDABLE and ch not in reply_channels(store):
        return f"replies are off for {ch} ({words.name('replies')})"
    if no_sender(store, ch): return no_sender(store, ch)     # switched on, and still no road out of here
    if ch == 'email': return send_probe(store, ch)
    return ''

def connect_fix(store, kind, at: dict = None) -> dict | None:
    """A SEND CARD WHOSE CHANNEL IS NOT CONNECTED SAYS SO (the owner, 2026-11-08): {says, label, href} - "LinkedIn isn't connected" and its
    Connect LinkedIn, which opens that connection's card - else None. `kind`: a reply's channel or an act's connector type (a post's
    `linkedin`). One answer for every card: the reply, an agent's email, a post, a chat reply. An email with no mailbox at all had Send lit,
    and the press came back "no mailbox is connected"."""
    k = str(kind or '').lower()
    if not k: return None
    from .imapmail import HOSTS
    from . import connectorcatalog
    from .readonce import connectors
    cards = connectors(store)
    live ={str(c.get('Type') or '').lower() for c in cards if c.get('Active')}
    if k == 'email':
        # ...and a mailbox connected whose card cannot SEND (send_probe: no Mail.Send granted, no SMTP host) says so the same way, with its
        # fix: the reply card showed Copy alone, the reason only in Copy's hover, and nothing to press to get Send back
        if live & {*MAILBOXES, *HOSTS}:
            why, fix = send_probe(store, k), block_fix(store, k)
            return {'says': f"Email can't be sent from here: {why}", 'waits': 'the draft waits here until it can', **fix} if why and fix else None
        # ...its button opens the mailbox's own card - one set up and switched off, else Email's section, where each mailbox has its card
        had = next((str(c.get('Type')).lower() for c in cards if str(c.get('Type') or '').lower() in (*MAILBOXES, *HOSTS)), '')
        return {'says': 'No mailbox is connected', 'label': 'Connect email', 'href': f'#connector={had}' if had else MAIL[1]}
    # ...and A PICTURE with nothing that can draw it (images.pick: no image card, no AI card whose models include an image model) is the images
    # section's Connect - "paste this prompt into another app" was the agent's own way round a missing card (the owner, 2026-11-25)
    if k == 'images':
        from . import images
        return None if images.pick(store) else {'says': 'No image model is connected', 'label': 'Connect an image model', 'href': words.href('images')}
    # ...an act's network by the Connections page's own rule (connectorcatalog.signed_in): a LinkedIn card switched on and never signed in
    # had Post to LinkedIn lit over it (the walks, 2026-11-18)
    # ...BY ITS ONE STATE (connectorcatalog.state; the judge's look, 2026-11-20: a LinkedIn card signed in once and since signed out kept "Post to
    # LinkedIn" lit, and the press failed into "LinkedIn isn't signed in"): only a connection that can act now takes the press - connected, or
    # failing for a moment; anything else is its Connect, with the draft kept to copy
    card = connectorcatalog.by_type(k)
    if not card: return None
    srcs = store.list_sources() if hasattr(store, 'list_sources') else ()
    mine = [c for c in cards if str(c.get('Type') or '').lower() == k]
    # ...AND ANOTHER PLACE OF A CONNECTED KIND IS ANOTHER CARD (`at`: where a call reads, docsync.place; the owner, 2026-12-14: "probably new card i
    # assume. Why does the agent not ask me to add it no?"): connected only where a card of his points there; else its Connect opens a new card of
    # that kind under Connections - Add another - filled in with that place and how it signs in, never a secret: that is his to type on it
    if at:
        from .docsync import at_words, points_at, where_of
        if any(points_at(c, at) and connectorcatalog.state(c, srcs)['state'] in ('connected', 'failing') for c in mine): return None
        where, name = at_words(where_of(k, at)), card.get('title') or k
        from urllib.parse import quote
        return {'says': f"No {name} card of yours points at {where} yet", 'label': f'Connect {name}',
                'href': f"#connector={k}&add={quote(json.dumps(at, separators=(',', ':')), safe='')}", 'waits': 'it runs once that card tests green',
                'title': f'Opens a new {name} card for {where} under Connections - your password goes on that card'}
    # ...and one set up and switched off takes it too: his press switches it on (proposals._run, the owner 2026-11-25)
    if any(connectorcatalog.state(c, srcs)['state'] in ('connected', 'failing') or not c.get('Active') and connectorcatalog.set_up(c, srcs)
           for c in mine): return None
    name, st = card.get('title') or k, (connectorcatalog.state(mine[0], srcs)['state'] if mine else 'off')
    says = {'signed_out': f'{name} needs you to sign in again', 'not_signed_in': f"{name} isn't signed in"}.get(st, f"{name} isn't connected")
    return {'says': says, 'label': f'Connect {name}', 'href': f'#connector={k}', 'waits': 'the draft waits here - copy it to post it yourself'}


def waits_on(store, c: dict) -> list:
    "The cards waiting for card `c` to point where they read (connect_fix's `at`), or for his sign-in on it (`signin`): what its first green Test settles."
    from .docsync import points_at
    from .reports import card_of
    out = []
    for r in store._rows("SELECT * FROM review WHERE Kind='action' AND Status='pending' AND (DraftText LIKE '%\"connect\"%' OR DraftText LIKE '%\"signin\"%') ORDER BY ReviewId"):
        try: p = json.loads(r.get('DraftText') or '{}')
        except (TypeError, ValueError): continue
        if not isinstance(p, dict): continue
        if p.get('signin') and str(p.get('connector_id')) == str(c.get('ConnectorId')): out.append(r)
        elif isinstance(p.get('connect'), dict) and card_of(p.get('type')) == c.get('Type') and points_at(c, p['connect']): out.append(r)
    return out


def review_connect(store, r: dict, memo: dict = None) -> dict | None:
    """connect_fix for one waiting card: an agent's act by its connector's card (a post's `linkedin`), a draft by its channel - None for an
    act on a road of its own (an invoice, a meeting) or a card whose channel is connected. `memo`: one answer per channel for a list."""
    try: p = json.loads((r.get('FinalText') or r.get('DraftText') or '{}') if r.get('Kind') == 'action' else (r.get('Deliver') or '{}')) or {}
    except (TypeError, ValueError): p = {}
    p = p if isinstance(p, dict) else {}
    if r.get('Kind') == 'action' and p.get('action') == 'add_signature':
        # ...a form that needs his saved signature: its one move opens Settings at Your signature (handsign.where), until one is saved
        from . import handsign
        return None if handsign.stored() else {'says': 'Draw or upload it once in Settings', 'label': 'Add your signature', 'href': handsign.where(),
                                               'waits': 'the agent signs the form as soon as you save it', 'title': 'Opens Settings at Your signature'}
    if r.get('Kind') == 'action' and p.get('action') == 'run_tool' and isinstance(p.get('connect'), dict):     # ...raised for another place
        from .reports import card_of
        return connect_fix(store, card_of(p.get('type')), p['connect'])
    if r.get('Kind') == 'action':
        from . import connectorcatalog
        act = connectorcatalog.action_for(p.get('type'), p) if p.get('action') == 'run_tool' else None
        k = act['card'] if act else None
        # ...and any call on a connection switched off: Connect where it is not set up, else his press switches it on
        if not k and p.get('action') == 'run_tool' and str(p.get('connector_id') or '').isdigit():
            c = store.get_connector(int(p['connector_id'])) or {}
            k = None if c.get('Active') and not connectorcatalog.signed_out(c) else str(c.get('Type') or '').lower() or None
            if k and p.get('signin') and (fix := connect_fix(store, k)): return {**fix, 'waits': 'it goes on by itself once you have'}
    elif p.get('kind') == 'calendar' and p.get('connect'):        # ...a meeting raised while its calendar could not write
        from .calwrite import connect_of
        return connect_of(store, p)
    # ...a bare review row (rv.*) carries no Channel: the mail it answers says it
    else:
        from .continuity import answers
        m = store.get_message(mid) if (mid := answers(r)) and not (r.get('Channel') or p.get('channel')) else None
        k = None if p.get('kind') in OWN_ROAD else str(r.get('Channel') or p.get('channel') or (m or {}).get('Channel') or '').lower()
        # ...a reply on a channel that takes none here (a ticket, a report) has nothing to connect; an act's own connection always has
        # (the card round, 2026-11-18: a tracker comment's card had Post lit with its tracker never connected)
        if k in NEVER: return None
    if not k: return None
    memo = {} if memo is None else memo
    if ('connect', k) not in memo: memo[('connect', k)] = connect_fix(store, k)
    if memo[('connect', k)] or k != 'email' or r.get('Kind') == 'action': return memo[('connect', k)]
    # ...and a letter on a task whose profile has no mailbox (no_from): asked only where a second profile makes that possible, once a list
    if 'hats' not in memo:
        from . import workstreams
        memo['hats'] = len(workstreams.streams(store)) > 1
    return no_from(store, r) if memo['hats'] else None


def block_fix(store, channel) -> dict | None:
    """...and the button that lifts it, branch for branch with send_block: the reason named a place ("(Settings → Replies)",
    "its card"), the row gets the way there. None where nothing here lifts it - a Teams chat is answered in Teams."""
    ch = (channel or '').lower()
    if not ch or ch in NEVER: return None
    if _inbox_off(store, ch): return {'label': f'Open the {INBOX_NAMES[ch]} card', 'href': f'#connector={ch}'}
    if ch in SENDABLE and ch not in reply_channels(store): return dict(zip(('label', 'href'), REPLIES))
    if ch == 'email' and (why := send_probe(store, ch)):
        if 'Mail.Send' in why: return {'label': 'Sign in again', 'href': '#connector=outlook'}
        # ...a card with no SMTP host is fixed on that card, not by connecting another mailbox
        from .imapmail import HOSTS
        card = next((str(c['Type']).lower() for c in store.list_connectors() if c.get('Active') and str(c.get('Type') or '').lower() in ('imap', *HOSTS)), '')
        return {'label': 'Open the mail card', 'href': f'#connector={card}'} if card else dict(zip(('label', 'href'), MAIL))
    return None


GUARD = ("this text still carries a {mark}...] placeholder. Credentials, SSNs and dates of birth are taken out of PROMPTS "
         "(redact.py), never out of the owner's own mail - so a placeholder in something addressed "
         "to a person means a prompt's text was reused as the message. Rewrite it from the thread.")


def _no_placeholder(body, subject=''):
    """Refuse rather than deliver a hole. The recipient would read `[redacted:aws-key]` where a
    sentence belongs, and neither they nor the owner would ever learn why."""
    if redact.holds_placeholder(body) or redact.holds_placeholder(subject):
        raise RuntimeError(GUARD.format(mark=redact.MARK))


def mailboxes(store, tid=None) -> list:
    """The mailboxes a new email can be sent FROM: each active email source, then any mail card's own address - one row per
    address, the connector that sends as it beside it (the owner, 2026-10-09: "add from mailbox picker"). `tid`: only those the
    agent on that task may use - its profile's and the untagged ones (workstreams.may_use)."""
    from .readonce import kept
    from .workstreams import wall
    out = [dict(m) for m in kept(('mailboxes', id(store)), lambda: _mailboxes(store))]
    return [m for m in out if ok(m['address'])] if tid and (ok := wall(store, tid)) else out


def _mailboxes(store) -> list:
    from .channels import _cfg
    out, seen = [], set()
    cards = {c['ConnectorId']: c for c in store.list_connectors() if c['Active'] and c['Type'] in MAILBOXES}
    def add(address, cid):
        a = str(address or '').strip()
        if '@' not in a or a.lower() in seen or cid not in cards: return
        seen.add(a.lower()); out.append({'address': a, 'connector_id': cid, 'kind': cards[cid]['Type'], 'card': cards[cid]['Name']})
    for s_ in store.list_sources():
        if s_.get('Channel') == 'email': add(s_.get('Address'), s_.get('ConnectorId'))
    for cid, c in cards.items(): add(_cfg(c).get('address') or _cfg(c).get('account'), cid)
    return out


def _box(store, mailbox): return next((m for m in mailboxes(store) if m['address'].lower() == str(mailbox or '').strip().lower()), None) if mailbox else None


def card_signature(store, mailbox) -> str:
    """The signature saved on the card that sends as this mailbox - '' when it has none, and the global one is used.
    Two mailboxes are two hats: mail from the second one went out under the first one's name and title. One sign-in can read
    both (a shared mailbox on the same Outlook card), so the card keeps one per address - `signatures` - over its own. An
    address saved blank there is blank on purpose: the one in Settings, not the card's (that one is the other hat's)."""
    from .channels import _cfg
    box = _box(store, mailbox)
    c = store.get_connector(box['connector_id']) if box else None
    if not c: return ''
    cfg = _cfg(c)
    per = {str(k).strip().lower(): v for k, v in cfg['signatures'].items()} if isinstance(cfg.get('signatures'), dict) else {}
    a = box['address'].lower()
    return str((per[a] if a in per else cfg.get('signature')) or '').strip()


def task_mailbox(store, tid) -> str | None:
    """The mailbox a task's mail came IN on - its newest inbound email's - while a connected card still sends as it. A new
    message on that task goes out from there by default, not from whichever Outlook card happens to be first. Never one of another
    profile's: a task moved to a profile answers from that profile's own."""
    if not tid: return None
    have = {m['address'].lower(): m['address'] for m in mailboxes(store, tid)}
    for m in reversed(store.list_messages(int(tid))):
        if m.get('Direction') == 'out' or str(m.get('Channel') or '').lower() != 'email': continue
        a = have.get(str(m.get('SourceName') or '').strip().lower())
        if a: return a
    return None


def from_box(store, tid=None, msg: dict = None, mailbox: str = None) -> str | None:
    """THE MAILBOX A SEND LEAVES FROM - the one answer its send, its card and its agent read (the red team, round 6: it left from the first
    Outlook card, another profile's): the pick named (`mailbox`); else where mail `msg` it answers came in, while its task may use it; else
    where its task's mail came in, or its profile's own; else one its task may use. Fixable, with where a mailbox is connected, where none
    may - never another profile's. None only where no mailbox address is known at all: its sender's own sign-in sends (send_out)."""
    from . import workstreams
    if mailbox:
        if not (box := _box(store, mailbox)): raise Fixable(f'{mailbox} is not a connected mailbox any more - pick another one to send from', *MAIL)
        return box['address']
    if msg and msg.get('Direction') != 'out' and (box := reply_from(msg)) and workstreams.may_use(store, tid, box): return box
    if (box := task_mailbox(store, tid) or workstreams.own_mailbox(store, tid)): return box
    if (mine := mailboxes(store, tid)): return mine[0]['address']
    if not mailboxes(store): return None
    name = workstreams.names(store).get(workstreams.of_task(store, int(tid)))
    raise Fixable((f"this task is under the profile {name}, and no connected mailbox is {name}'s or every profile's" if name else
                   "this task is under no profile, and every connected mailbox is one profile's own") + ', so it has no mailbox to leave from', *MAIL)


def reply_from(m: dict) -> str | None:
    "The mailbox a reply to message `m` leaves from - the one it came in on (reply_to_message); None for a chat's line."
    box = str((m or {}).get('SourceName') or '').strip()
    return box if str((m or {}).get('Channel') or '').lower() == 'email' and '@' in box else None


# A TASK MOVED TO ANOTHER PROFILE ANSWERS FROM THAT PROFILE'S MAILBOX (the owner, 2026-11-27: "if you change profile of a item it should go out
# from the new profile if it's connected to email"). A profile may hold several: the one the thread came in on is kept while it is the
# task's profile's (a reply, in its thread); else the thread lives in a mailbox the task no longer uses, and the answer is a NEW email from
# the new profile's - same people, same subject, the mail it answers quoted under it (answer_new). One decision, read by the card, the
# agent's answer, the signature and the send
def moved(store, tid, msg: dict) -> bool:
    "Is the mailbox mail `msg` came in on one task `tid` may not use any more - its task was moved to another profile?"
    from .workstreams import may_use
    box = reply_from(msg)
    return bool(box and tid and not may_use(store, tid, box))


def reply_box(store, tid, msg: dict) -> str | None:
    """The mailbox an answer to mail `msg` on task `tid` leaves from: the one it came in on, else - its task moved - the task's own
    (from_box). Fixable, with both ways past it, when the profile it was moved to has no mailbox."""
    box = reply_from(msg)
    if not moved(store, tid, msg): return box
    from . import workstreams
    try: return from_box(store, tid)
    except Fixable as e:
        was = workstreams.names(store).get(workstreams.of_account(store, box))
        raise Fixable(f"{e} - connect one, or move this task back" + (f' to {was}' if was else ''), *MAIL) from None


def quoted(msg: dict, cap: int = 20000) -> str:
    "Mail `msg` as it stands under an answer to it: who wrote it and when, each of its lines marked."
    who = ' '.join(filter(None, [str(msg.get('FromName') or '').strip(), f"<{msg['FromEmail']}>" if msg.get('FromEmail') else ''])) or 'they'
    when = str(msg.get('SentAt') or '')[:16].replace('T', ' ')
    return (f"On {when}, {who} wrote:" if when else f"{who} wrote:") + '\n' + '\n'.join(f'> {l}'.rstrip() for l in str(msg.get('BodyText') or '')[:cap].splitlines())


def as_new(env: dict, msg: dict) -> dict:
    """A moved reply's envelope (`moved`: the mailbox it leaves from) as the new email it goes as: its people, Re: its subject. The card's own
    envelope stays a reply's - moved back, it answers in its thread again."""
    return {'channel': 'email', 'to': env.get('to') or [msg.get('FromEmail')], 'cc': env.get('cc'), 'mailbox': env['moved'],
            'subject': ' '.join(str(env.get('subject') or '').split()) or re_subject(msg.get('Subject')), **({'bcc': env['bcc']} if env.get('bcc') else {})}


def answer_new(store, msg: dict, body: str, env: dict, html=None) -> dict:
    "Send the answer to mail `msg` as that new email, the mail it answers quoted under the words as a reply in its thread would carry it."
    new = as_new(env, msg)
    if html:
        from html import escape
        html += '<br><br>' + escape(quoted(msg)).replace('\n', '<br>')
    sent = send_out(store, 'email', new['to'], new['subject'], f'{body}\n\n{quoted(msg)}', cc=new['cc'], attachments=env.get('attachments'),
                    mailbox=new['mailbox'], **({'bcc': new['bcc']} if new.get('bcc') else {}), **({'html': html} if html else {}))
    return {**sent, 'mailbox': sent.get('mailbox') or new['mailbox']}


def _from(store, rv: dict) -> str | None:
    "leaves_from, raising where the send itself would be refused for want of a mailbox (Fixable)."
    try: env = json.loads((rv or {}).get('Deliver') or '{}') or {}
    except (TypeError, ValueError): env = {}
    if not isinstance(env, dict) or env.get('kind') not in (None, '', 'reply') or (rv or {}).get('Kind') == 'action': return None
    if env.get('move') and env.get('mailbox'): return env['mailbox']         # ...one whose press moves its task: where it goes from then (workstreams.move_to)
    if new_mail(env):
        if str(env.get('channel') or 'email').lower() != 'email': return None
        return from_box(store, rv.get('TaskId'), mailbox=env.get('mailbox'))
    mid = rv.get('AnswersMid') or rv.get('MessageId')
    return reply_box(store, rv.get('TaskId'), store.get_message(mid)) if mid else None


def leaves_from(store, rv: dict) -> str | None:
    """THE MAILBOX A CARD'S SEND LEAVES FROM, as the send itself takes it (verdicts.send) - what its card and its agent are told, so neither
    says another (walk 25: "goes from alex@northwind.example" over a reply leaving from Harbor's). A new email's own pick, else its
    task's (from_box); a reply's is where the mail it answers came in, or its task's own once moved to another profile (reply_box). None: a
    chat's line, an act, or no mailbox known before the send."""
    try: return _from(store, rv)
    except Fixable: return None


def no_from(store, rv: dict) -> dict | None:
    """A letter whose task's profile has NO MAILBOX to leave from, as its card says it before any press - {says, label, href, waits}, the
    send's own refusal and its fix (review_connect) - else None. It is never sent from another profile's.
    Only a task with no mailbox it may use can be refused (from_box), so any other is answered by that one read - the rail asks this of
    every waiting card on every build, and the whole road read the task's every message for it."""
    if not (tid := (rv or {}).get('TaskId')) or mailboxes(store, tid): return None
    try: _from(store, rv)
    except Fixable as e: return {'says': str(e)[:1].upper() + str(e)[1:], **e.fix, 'waits': 'the draft waits here until it can'}
    return None


def shown_from(store, rv: dict, many: bool = None) -> str | None:
    """leaves_from, for the card - only where he has two mailboxes to tell apart: with one, its card is as it was. `many`: that count,
    asked once by a caller drawing many cards (a page's read asks the database a bounded number of times, never once per card)."""
    if many is None: many = len(mailboxes(store)) > 1
    return leaves_from(store, rv) if many else None


def send_out(store, channel: str, to, subject: str, body: str, cc: list = None, attachments: list = None,
             mailbox: str = None, html: str = None, bcc: list = None) -> dict:
    """Send something nobody asked for: a report going OUT, to an address the owner chose.

    reply_to_message answers a message - it reads the mailbox, thread id and chat id off the row
    that arrived. An outbound report has no such row, so the destination has to be given. Same
    senders underneath, same credentials, same channel switches: a channel the owner turned off
    for replies is off for this too, because "Taskuary may write to Slack" is one decision and
    not two.
    """
    _no_placeholder(body, subject)
    to = [t.strip() for t in (to if isinstance(to, (list, tuple)) else str(to or '').split(',')) if str(t).strip()]
    ch, cc, bcc = (channel or 'email').lower(), addrs(cc), addrs(bcc)
    if (cc or bcc) and ch != 'email':
        raise RuntimeError(f'{ch} has no cc - only mail can copy somebody in')
    # the files on the draft go with it: a message the owner STARTED (outbox, a task's own emails) sent here without them
    # while its card listed them as attached (2026-10-09) - and a channel that cannot carry a file says so, before sending
    if attachments and ch != 'email':
        raise RuntimeError(f'{ch} cannot carry the attached files from here - remove them, or send this one by email')
    # a channel with no sender at all falls through to the line below that names what DOES work - not "switched off"
    if not no_sender(store, ch) and not can_reply(store, ch):
        raise Fixable(f'sending on {ch} is switched off - the reply settings decide which channels '
                      'Taskuary may write to, and they govern outbound reports too', *REPLIES)
    if ch == 'email':
        if not to: raise RuntimeError('no recipient - an outbound email needs an address')
        # ...and a name is none: "To: <a bank's name>" reached the card (2026-11-09) - it never reaches a provider as the recipient
        if bad := [t for t in to if '@' not in t]: raise RuntimeError(f"{', '.join(bad)} is not an email address - give theirs in To")
        # FROM the mailbox picked, else the one mailbox answer (from_box) - through the card that owns that address, never a guess at another one
        from .imapmail import send_smtp
        if (box := _box(store, from_box(store, mailbox=mailbox))):
            if box['kind'] == 'outlook':
                return send_email(store, to, subject or '(no subject)', body, mailbox=box['address'], connector_id=box['connector_id'],
                                  cc=cc, bcc=bcc, attachments=attachments, **({'html': html} if html else {}))
            return send_smtp(store, store.get_connector(box['connector_id'], with_secret=True), to, subject or '(no subject)', body,
                             cc=cc, bcc=bcc, attachments=attachments, **({'html': html} if html else {}))
        # ...no mailbox address known at all: the mail card's own sign-in - Graph when the Outlook card is connected, else the IMAP card's SMTP
        c = store.get_connector_by_type('outlook')
        if c and c.get('Active'):
            return send_email(store, to, subject or '(no subject)', body, cc=cc, bcc=bcc, attachments=attachments, **({'html': html} if html else {}))
        box = next((store.get_connector(x['ConnectorId'], with_secret=True) for x in store.list_connectors()
                    if x['Type'] in ('gmail', 'imap') and x['Active']), None)
        if not box: raise Fixable('no mailbox is connected to send from', *MAIL)
        return send_smtp(store, box, to, subject or '(no subject)', body, cc=cc, bcc=bcc, attachments=attachments, **({'html': html} if html else {}))
    if ch == 'teams':
        if not to: raise RuntimeError('no chat id - a Teams message needs one to land in')
        return send_teams(store, to[0], f'**{subject}**\n\n{body}' if subject else body)
    if ch in ('telegram', 'whatsapp'):
        from . import messengers
        if not to: raise RuntimeError(f'no chat id - a {ch} message needs one to land in')
        return (messengers.tg_send if ch == 'telegram' else messengers.wa_send)(
            store, to[0], f'{subject}\n\n{body}' if subject else body)
    if ch == 'imessage':
        from .imessage import send_text
        if not to: raise RuntimeError('no chat id - an Apple Messages message needs the chat guid to land in')
        return send_text(store, to[0], f'{subject}\n\n{body}' if subject else body)
    if ch == 'slack':
        if not to: raise RuntimeError('no channel id - a Slack message needs one to land in')
        return send_slack(store, to[0], f'*{subject}*\n\n{body}' if subject else body)
    if ch == 'discord':
        from .devtools import discord_send
        if not to: raise RuntimeError('no channel id - a Discord message needs one to land in')
        return discord_send(store, to[0], f'**{subject}**\n\n{body}' if subject else body)
    if ch in CHAT_SERVERS:
        from . import chatservers
        if not to: raise RuntimeError(f'no room id - a {ch} message needs one to land in')
        return chatservers.send(store, ch, to[0], f'{subject}\n\n{body}' if subject else body)
    raise RuntimeError(f'cannot send on {ch} - email, Teams, Telegram, WhatsApp, Apple Messages, '
                       'Discord, Mattermost, Rocket.Chat, Matrix and Google Chat can carry a report out')


# ── where a report may be SENT: the destinations the builder is allowed to offer ────────
# A chat id is a Graph id or a WhatsApp JID - nothing anyone can look up, and a typo is a
# silent failure at 6am - so the report builder PICKS both the channel and the destination
# out of what Taskuary can actually reach today. A channel with no connection behind it, or
# one switched off under Settings → Replies, is not an option at all.
REPORTABLE = ('email', 'teams', 'slack', 'telegram', 'whatsapp', 'imessage', 'discord',
              'mattermost', 'rocketchat', 'matrix', 'google_chat')   # what send_out can carry
MAILBOXES = ('outlook', 'gmail', 'imap')


def send_channels(store) -> list:
    """The channels a report can go out on right now: send_out can carry them, replies are on
    for them, and a connector of that kind is active."""
    live = {c['Type'] for c in store.list_connectors() if c['Active']}
    have = lambda ch: bool(live.intersection(MAILBOXES)) if ch == 'email' else ch in live
    return [ch for ch in REPORTABLE if can_reply(store, ch) and have(ch)]


def _chat_id(channel: str, cid) -> str:
    """'whatsapp:1555...@s.whatsapp.net' -> the JID; 'teams:19:x@thread.v2' -> '19:x@thread.v2'."""
    cid = str(cid or '')
    return cid[len(channel) + 1:] if cid.lower().startswith(f'{channel}:') else cid


def input_chats(store) -> dict:
    """{channel: {address}} for every chat this install READS - and therefore must never write to.

    A source is an inbox. Offering one as a destination made "Assistant for Backend Monitoring" post
    its alert into the group it takes messages from, because nobody chose that address: the picker
    defaulted to the most recently active chat and a busy input group is always that (the owner,
    2026-09-17: "it should never send to input channels").

    EMAIL IS EXEMPT. An email source is the owner's own mailbox, and mailing yourself is an ordinary
    thing a report does - one of them is doing it today. Only chat channels are inboxes in this sense.
    """
    out = {}
    for src in store.list_sources():
        ch = str(src.get('Channel') or '').strip().lower()
        to = str(src.get('Address') or '').strip()
        if not ch or not to or ch == 'email' or ch in MAILBOXES: continue
        out.setdefault(ch, set()).add(to)
    return out


def refuse_input_chat(store, channel: str, to) -> str:
    """Why this send must not happen, or '' if it may. Enforced at the DOOR, not only in the picker:
    a report configured before the picker knew better still holds the old address, and would go on
    posting into that group every run (report #140 did)."""
    ch = str(channel or '').strip().lower()
    reading = input_chats(store).get(ch) or set()
    if not reading: return ''
    tos = to if isinstance(to, (list, tuple, set)) else [x.strip() for x in str(to or '').split(',') if x.strip()]
    bad = [x for x in tos if str(x).strip() in reading]
    return (f"{', '.join(bad)} is a chat Taskuary READS on {ch} - it is an inbox, not a destination"
            if bad else '')


def send_targets(store) -> list:
    """[{'channel', 'to': [{'to', 'name', 'hint'}]}] - every destination known on every
    channel a report can go out on. Destinations with message history are newest first;
    configured destinations with no history follow them. Email also gets the full address
    book, and is the one channel where typing a new address still makes sense."""
    from .channels import _cfg
    seen = {ch: {} for ch in send_channels(store)}

    reading = input_chats(store)

    def add(ch, to, name='', hint='', last='', mine=False):
        to = str(to or '').strip()
        if not to or ch not in seen: return
        # an inbox is not a destination, however much traffic it has seen
        if to in (reading.get(ch) or set()): return
        r = seen[ch].setdefault(to, {'to': to, 'name': '', 'hint': '', 'mine': False, '_last': ''})
        if mine: r['mine'] = True
        if name and not r['name']: r['name'] = name
        if last and str(last) >= r['_last']:
            r['_last'] = str(last)
            if hint: r['hint'] = hint
        elif hint and not r['hint']:
            r['hint'] = hint

    for c in store.list_connectors():
        if not c['Active']: continue
        ch = 'email' if c['Type'] in MAILBOXES else c['Type']
        cfg = _cfg(c)
        # YOURS, and marked as such. The builder defaults to this rather than to whatever chat
        # spoke most recently, which is how an alert addressed itself to an input group.
        from .remote_assistant import configured_chat
        own_chat = configured_chat(cfg, ch) if ch == 'whatsapp' else cfg.get('assistant_chat') or cfg.get('notify_chat')
        add(ch, own_chat, f'you — your own {ch}',
            f"the chat Taskuary talks to you in, on the {c['Name']} card", mine=True)
        if ch == 'email': add(ch, cfg.get('address'), f"you — {cfg.get('address')}", f"the mailbox on the {c['Name']} card", mine=True)
    # WhatsApp's paired account knows about reachable chats that have never entered Taskuary:
    # notably groups excluded by the inbound source filter. They still belong in compose. A
    # stopped/old bridge must not take the saved conversation list down with it.
    if 'whatsapp' in seen:
        from . import messengers
        for c in store.list_connectors():
            if c.get('Active') and c.get('Type') == 'whatsapp':
                try:
                    for chat in messengers.wa_chats(c, store):
                        last = chat.get('last') or ''
                        n = int(chat.get('n') or 0)
                        hint = (f"{plural(n, 'recent message')}"
                                + (f", last {last}" if last else '')) if n else \
                               ('available in your paired WhatsApp account'
                                + (f", last {last}" if last else ''))
                        add('whatsapp', chat.get('jid'), chat.get('name') or '', hint, last)
                except RuntimeError as e:
                    logger.debug(f'WhatsApp roster unavailable; using saved chats: {e}')
    # These calls deliberately have no cap. The picker only renders five until somebody
    # searches, but its search must cover every known conversation, not an arbitrary newest 200.
    for r in store.chats(None):
        ch = (r['Channel'] or '').lower()
        add(ch, _chat_id(ch, r['Cid']), r['Name'],
            f"{plural(r['N'], 'message')}, last {(r['Last'] or '')[:16]}", r['Last'])
    if 'email' in seen:
        for p in store.people(None):
            add('email', p['Email'], p['Name'],
                f"{plural(p['N'], 'message')}, last {(p['Last'] or '')[:16]}", p['Last'])
    # a WhatsApp chat is named and numbered (wanames): the picker searches those, and its JID is only the small line under them
    if 'whatsapp' in seen:
        from . import wanames
        for r in wanames.fill(store, list(seen['whatsapp'].values()), key='to'): r['name'] = wanames.label(r['to'], r['name'])
    for tos in seen.values():
        for r in tos.values():
            if not r['name']: r['name'] = r['to']
    return [{'channel': ch, 'to': [
        {k: v for k, v in r.items() if not k.startswith('_')}
        for r in sorted(tos.values(), key=lambda x: (x['_last'], x['name'].lower()), reverse=True)
    ]} for ch, tos in seen.items()]


def _audience_line(label, groups):
    from .terminal import fence
    parts = []
    for role in ('to', 'cc'):
        raw = groups.get(role)
        if not isinstance(raw, list): continue
        addresses = [' '.join(a.split())[:120] for a in raw if isinstance(a, str) and '@' in a]
        if not addresses: continue
        extra = f' (+{len(addresses)-10} more)' if len(addresses) > 10 else ''
        parts.append(role + ' ' + fence(', '.join(addresses[:10])) + extra)
    return label + ' — ' + ' · '.join(parts) if parts else ''


def visible_recipients(msg: dict) -> str:
    """Historical To/Cc on this message, never a suggestion to add someone to a reply."""
    if str(msg.get('Channel') or '').lower() != 'email': return ''
    try: rec = json.loads(msg.get('RecipientsJson') or '{}')
    except (ValueError, TypeError): return ''
    return _audience_line('On this email', rec) if isinstance(rec, dict) else ''


def reply_audience(store, msg: dict) -> str:
    """Show the actual options for this message before drafting, with no preferred audience."""
    if str(msg.get('Channel') or '').lower() != 'email' or msg.get('Direction') == 'out' or msg.get('Status') in ('context', 'history'):
        return ''
    try:
        env = reply_envelope(store, msg)
        direct = reply_envelope(store, msg, 'reply_to') if env and len(env['to']) + len(env['cc']) > 1 else None
    except (ValueError, TypeError, AttributeError):
        return ''  # Incomplete mailbox metadata must not suppress the message itself.
    if not direct: return ''
    return '\n'.join((_audience_line('Reply target (only=true, add selected cc if needed)', direct),
                      _audience_line('Reply all (only=false)', env)))


def reply_envelope(store, msg: dict, mode: str = 'reply_all'):
    """Who an email reply goes to (PW-063): Reply all by default - the sender (or the message's Reply-To),
    the original To and CC participants, the sending mailbox's own addresses excluded, deduplicated case-
    insensitively, never a BCC - or Reply to: the sender alone. None for anything that is not email."""
    if str((msg or {}).get('Channel') or '').lower() != 'email': return None
    from .ingest import owner_addresses, own_addresses
    try: rec = json.loads(msg.get('RecipientsJson') or '{}') or {}
    except (TypeError, ValueError): rec = {}
    try: meta = json.loads(msg.get('MailMetaJson') or '{}') or {}
    except (TypeError, ValueError): meta = {}
    own = {str(msg.get('SourceName') or '').lower()} | {a.lower() for a in owner_addresses(store)} | {a.lower() for a in own_addresses(store)}
    own.discard('')
    def clean(seq, skip):
        out = []
        for a in seq or []:
            a = str(a or '').strip().lower()
            if a and '@' in a and a not in own and a not in skip and a not in out: out.append(a)
        return out
    # the sender, or where they asked to be answered (Reply-To - the pollers keep it as a list) - and when the newest line is the owner's
    # OWN mail, the answer goes on to whom they wrote, never back to themselves (2026-10-06)
    rt = meta.get('reply_to')
    to = clean([rt] if isinstance(rt, str) else rt, set()) or clean([msg.get('FromEmail')], set()) or clean(rec.get('to'), set())[:1]
    if mode == 'reply_all':
        to += clean(rec.get('to'), set(to))
        cc = clean(rec.get('cc'), set(to))
    else: cc = []
    return {'kind': 'reply', 'mode': 'reply_all' if mode == 'reply_all' else 'reply_to', 'to': to, 'cc': cc}


def new_mail(env: dict) -> bool:
    """Does an envelope go out as NEW mail, not as a reply on the thread that asked - not files, a cc or a failed try's bookkeeping.
    A reply whose people the card set is still a reply: its channel's block holds it, and what it asked is watched (verdicts.decide)."""
    env = env if isinstance(env, dict) else {}
    return env.get('kind') not in (None, '', 'reply') or (not env.get('kind') and bool(env.get('to') or env.get('channel')))
def outgoing(env: dict) -> bool:
    "Does an envelope name a destination of its own (new mail, a reply with its people set) - not files, a cc or a failed try's bookkeeping."
    return new_mail(env) or bool((env if isinstance(env, dict) else {}).get('to'))


def review_envelope(store, rv: dict) -> dict:
    """WHERE A REVIEW'S WORDS GO - the one answer the card, the send, the agent's "it went to" and the "already answered" check all read:
    the envelope it went out on once sent; its own envelope when it names a destination (new mail, a reply with its people set); else the
    reply to the mail that asked (AnswersMid), as the send works it out (reply_envelope - Reply all, the Reply-To honoured). The agent was
    told a reply went to the From address when the card had sent it to the Reply-To, and a second draft followed."""
    def load(f):
        try: d = json.loads((rv or {}).get(f) or '{}') or {}
        except (TypeError, ValueError): d = {}
        return d if isinstance(d, dict) else {}
    went = load('DeliveryEnvelope').get('envelope')
    if isinstance(went, dict) and went.get('to'):
        off = load('DeliveryReceipt').get('refused') or {}        # ...less whom its server refused (not_reached): it never reached them
        return {**went, **{k: [a for a in went[k] if a not in off] for k in ('to', 'cc', 'bcc') if isinstance(went.get(k), list)}}

    env = load('Deliver')
    if outgoing(env): return env
    mid = (rv or {}).get('AnswersMid') or (rv or {}).get('MessageId')
    m = store.get_message(int(mid)) if mid else None
    return {**(reply_envelope(store, m) or {'kind': 'reply'}), **({'cc': env['cc']} if env.get('cc') is not None else {})}


def not_reached(sent) -> str:
    "' The mail server refused x (550 no such user) - it did not reach them.' for a receipt naming whom its server refused - '' for any other."
    off = (sent.get('refused') or {}) if isinstance(sent, dict) else {}
    return f" The mail server refused {', '.join(f'{a} ({w})' for a, w in off.items())} - it did not reach {'them' if len(off) > 1 else 'that address'}." if off else ''


UNKNOWN_ERRORS = (requests.exceptions.Timeout, requests.exceptions.ConnectionError, TimeoutError,
                  smtplib.SMTPServerDisconnected, requests.exceptions.JSONDecodeError, UncertainDelivery)


# A REFUSAL BEFORE ANYTHING WENT IS NOT "DELIVERY UNKNOWN" (the owner, 2026-11-08: a WhatsApp reply read "Delivery has not been confirmed -
# Check delivery" when the bridge had answered 503 {"error": "not connected to WhatsApp"}): a channel that SAYS it is not connected, not
# signed in or refused the connection sent nothing - the owner reconnects and sends again. A bare 5xx stays unknown: a provider may have
# sent before it failed (test_review_delivery_safety)
NOT_SENT = re.compile(r'\bnot (connected|logged in|linked|signed in|paired|authenticated)\b|connection refused|ECONNREFUSED|actively refused', re.I)
def refused_before_send(error) -> bool: return isinstance(error, ConnectionRefusedError) or bool(NOT_SENT.search(str(error)))

def delivery_uncertain(error):
    """Transport loss, server errors and partial sends do not establish non-delivery - a refusal before anything went does."""
    # A read timeout describes a lost response, even if its details mention a disconnected stream.
    if isinstance(error, NotSent): return False
    if isinstance(error, (requests.exceptions.ReadTimeout, UncertainDelivery)): return True
    if refused_before_send(error): return False
    if isinstance(error, UNKNOWN_ERRORS): return True
    response = getattr(error, 'response', None)
    code = getattr(response, 'status_code', None) if response is not None else getattr(error, 'status', None)
    try:
        if int(code or 0) >= 500: return True
    except (TypeError, ValueError): pass
    text = str(error)
    if getattr(error, 'smtp_code', None) is not None: return False  # SMTP 550 is an explicit rejection
    return bool(re.search(r'\(5\d\d\)', text)
                or 'Messages.app did not answer within' in text
                or re.search(r'\b\d+ of \d+ parts were sent before it failed\b', text))


def _send_parts(send, pieces):
    """A later rejected chunk must not make the already-sent prefix retryable."""
    sent = []
    for piece in pieces:
        try: sent.append(send(piece))
        except Exception as e:
            if sent: raise UncertainDelivery(f'{len(sent)} message part(s) were sent before a later part failed: {e}') from e
            raise
    return sent[0]


def _rcpts(rows) -> list: return [str((r.get('emailAddress') or {}).get('address') or '').lower() for r in (rows or []) if isinstance(r, dict)]


def reconciliation_result(result):
    """Normalise receipts and explicit outcomes; an old None is always unverifiable.

    Providers may return absent only when they can establish that an attempt was not
    accepted. Missing a message in an eventually consistent Sent folder is not that.
    """
    if isinstance(result, dict):
        if result.get('state') == 'sent':
            receipt = result.get('sent')
            if isinstance(receipt, dict) and receipt.get('channel'): return result
        if result.get('state') in ('absent', 'unknown'): return result
        if result.get('channel'): return {'state': 'sent', 'sent': result}
    return {'state': 'unknown', 'reason': 'the provider could not verify the earlier delivery'}


def _reconcile_graph(store, box, body, since=None, conv=None, to=None, cc=None, subject=None):
    unknown = lambda why: {'state': 'unknown', 'reason': why}
    expected = ' '.join(str(body or '').split())
    if not expected: return unknown('the earlier attempted text is unavailable')
    try:
        tok = _graph_token(store, connector_id=_source_connector_id(store, 'email', box))
        params = {'$top': 100, '$orderby': 'sentDateTime desc',
                  '$select': 'id,sentDateTime,body,toRecipients,ccRecipients,subject'}
        filters = []
        if conv: filters.append("conversationId eq '" + str(conv).replace("'", "''") + "'")
        if since: filters.append(f'sentDateTime ge {since}')
        if filters: params['$filter'] = ' and '.join(filters)
        hdr = {'Authorization': f'Bearer {tok}', 'Prefer': 'outlook.body-content-type="text"'}
        r = requests.get(f'{GRAPH}/users/{box}/mailFolders/sentitems/messages', headers=hdr, timeout=20, params=params)
        if r.status_code >= 300: return unknown(f'the provider refused the delivery check ({r.status_code})')
        data = r.json() or {}
        for m in data.get('value') or []:
            if since and str(m.get('sentDateTime') or '') < since: continue
            if to is not None and set(_rcpts(m.get('toRecipients'))) != {a.lower() for a in addrs(to)}: continue
            if cc is not None and set(_rcpts(m.get('ccRecipients'))) != {a.lower() for a in addrs(cc)}: continue
            if subject and str(m.get('subject') or '') != subject: continue
            raw = (m.get('body') or {}).get('content') or ''
            if str((m.get('body') or {}).get('contentType') or '').lower() == 'html':
                from .channels import _clean
                raw = _clean(raw, every=False)        # compared with the words sent, never lengthened by a link's address
            text = ' '.join(str(raw).split())
            # Replies may carry the quoted original, but the WHOLE attempted text
            # must lead the message. A shared greeting is not a delivery receipt.
            if text == expected or text.startswith(expected + ' '):
                sent = {'channel': 'email', 'id': m.get('id'), 'to': _rcpts(m.get('toRecipients')),
                        'cc': _rcpts(m.get('ccRecipients')), 'reconciled': True}
                return {'state': 'sent', 'sent': sent}
        return unknown('the Sent folder does not show a matching receipt yet; this does not confirm that it was not sent')
    except Exception as e:
        logger.warning(f'could not reconcile an uncertain send: {e}')
        return unknown(f'the provider could not verify delivery ({str(e)[:160]})')


def reconcile_sent(store, msg: dict, body: str, since: str = None, to=None, cc=None):
    """Check an uncertain reply without treating lack of a receipt as safe to resend."""
    if str((msg or {}).get('Channel') or '').lower() != 'email' or not str(msg.get('ExternalId') or '').startswith('graph:'):
        return {'state': 'unknown', 'reason': 'this provider cannot verify an uncertain reply'}
    return _reconcile_graph(store, msg.get('SourceName') or _mailbox(store), body, since,
                            conv=msg.get('ConversationId'), to=to, cc=cc)


def reconcile_outbound(store, envelope: dict, body: str, since: str = None):
    """New messages use the same conservative receipt check as replies."""
    if str(envelope.get('channel') or '').lower() != 'email' or envelope.get('kind') in OWN_ROAD:
        return {'state': 'unknown', 'reason': 'this provider cannot verify an uncertain outbound message'}
    c = store.get_connector_by_type('outlook')
    if not c or not c.get('Active'):
        return {'state': 'unknown', 'reason': 'the sending mailbox cannot verify an uncertain outbound message'}
    picked = _box(store, envelope.get('mailbox'))       # it left from the mailbox it was sent from - checked there
    try: box = picked['address'] if picked and picked['kind'] == 'outlook' else _mailbox(store)
    except Exception as e: return {'state': 'unknown', 'reason': str(e)[:160]}
    return _reconcile_graph(store, box, body, since, to=envelope.get('to'), cc=envelope.get('cc'), subject=envelope.get('subject'))


def _smtp_box(store, address: str):
    """The IMAP/Gmail card that sends as this address; else the only one, when no Outlook card is on to send instead."""
    boxes = [x for x in store.list_connectors() if x['Type'] in ('gmail', 'imap') and x['Active']]
    hit = next((x for x in boxes if json.loads(x.get('ConfigJson') or '{}').get('address', '').lower() == str(address or '').lower()), None)
    if not hit and len(boxes) == 1 and not any(x['Type'] == 'outlook' and x['Active'] for x in store.list_connectors()): hit = boxes[0]
    return store.get_connector(hit['ConnectorId'], with_secret=True) if hit else None


def re_subject(s) -> str:
    """"Re: X" for a reply - once: answering "RE: X" or "Re: X" keeps it as it is, not "Re: Re: X"."""
    s = str(s or '').strip()
    return s if s.lower().startswith('re:') else f'Re: {s}'.strip()


def chat_quote(msg: dict) -> dict | None:
    """The chat line a reply answers, {id, text}, off its '<channel>:<chat>:<id>' (WhatsApp, Telegram, Teams) - None for one with
    no id. A Teams chat id carries colons itself, so a last part with an '@' ('19:...@thread.v2') names the chat, not a line in it."""
    ext = str(msg.get('ExternalId') or '')
    mid = ext.rsplit(':', 1)[-1] if ext.startswith(f"{msg.get('Channel')}:") and ext.count(':') >= 2 else ''
    if not mid or '@' in mid: return None
    return {'id': mid, 'text': ' '.join(str(msg.get('OwnText') or msg.get('BodyText') or '').split())[:300]}


def reply_to_message(store, msg: dict, body: str, to: list = None, cc: list = None, attachments: list = None, bcc: list = None,
                     subject: str = None, html: str = None) -> dict:
    """Answer wherever the request came from. The message row carries everything needed:
    the mailbox it arrived in, the Graph id for threading, or the chat id."""
    _no_placeholder(body)
    ch, ext = msg.get('Channel'), str(msg.get('ExternalId') or '')
    cc, bcc = addrs(cc), addrs(bcc)
    subj = ' '.join(str(subject or '').split()) or re_subject(msg.get('Subject'))     # the card's subject where the owner changed it
    # cc is a mail idea. A chat has members, not recipients, and quietly dropping the person the
    # owner meant to loop in is the one outcome worth refusing over
    if (cc or bcc) and ch != 'email':
        raise RuntimeError(f'a {ch} message has no cc - answer by email to copy somebody, '
                           'or add them to the chat itself')
    # Graph chat messages carry no bytes: a file in a Teams chat is a file in that chat's SharePoint
    # folder, referenced from the message. Until that exists, a draft carrying files can only go by
    # mail - and saying so beats sending the words and quietly dropping what they promise.
    if attachments and ch != 'email':
        raise RuntimeError(f'a {ch} message cannot carry a file - answer by email to attach these, '
                           'or share a link to them in the chat')
    if ch == 'email' and ext.startswith('imap:'):
        # mail that arrived over IMAP goes back over the provider's own SMTP, in-thread
        from .imapmail import send_smtp, reply_headers
        box = msg.get('SourceName') or ''
        c = next((store.get_connector(x['ConnectorId'], with_secret=True) for x in store.list_connectors()
                  if x['Type'] in ('gmail', 'imap') and x['Active']
                  and json.loads(x.get('ConfigJson') or '{}').get('address', '').lower() == box.lower()), None)
        if not c: raise Fixable(f'no mail connection is set up for {box}', *MAIL)
        return send_smtp(store, c, to or [msg.get('FromEmail')], subj,
                         body, cc=cc, bcc=bcc, attachments=read_attachments(attachments), **reply_headers(msg), **({'html': html} if html else {}))
    # ...and mail that came in another way (a forward, the push door) leaves through the SMTP mailbox it was addressed to - or
    # the only one there is when no Outlook is connected: the Graph road alone answered "the outlook connection is not set
    # up" with an IMAP mailbox connected and working (2026-10-06)
    smtp = None if ext.startswith('graph:') else _smtp_box(store, msg.get('SourceName')) if ch == 'email' else None
    if smtp:
        from .imapmail import send_smtp, reply_headers
        # in-thread only when the row kept the mail's own Message-ID: this road's conversation key is no mail id at all
        hdrs = reply_headers(msg)
        return send_smtp(store, smtp, to or [msg.get('FromEmail')], subj,
                         body, cc=cc, bcc=bcc, attachments=read_attachments(attachments), **(hdrs if hdrs.get('references') else {}), **({'html': html} if html else {}))
    if ch == 'email':
        return send_email(store, to or [msg.get('FromEmail')], subj,
                          body, ext[6:] if ext.startswith('graph:') else None, msg.get('SourceName'),
                          _source_connector_id(store, 'email', msg.get('SourceName')), cc=cc, bcc=bcc,
                          attachments=attachments, retitle=bool(subject), **({'html': html} if html else {}),
                          thread={'conv': msg.get('ConversationId'), 'sent': msg.get('SentAt'), 'from': msg.get('FromEmail')})
    if ch == 'teams':
        chat = (msg.get('ConversationId') or '')[6:]        # 'teams:19:...'
        if not chat: raise RuntimeError('this chat message has no chat id to answer in')
        q = chat_quote(msg)
        from . import chatformat                            # a text post shows **, # and [](...) as typed: spelled for the chat, as every chat's is
        return send_teams(store, chat, chatformat.render(body, 'teams', links=True) or body,
                          _source_connector_id(store, 'teams', msg.get('SourceName')), quote=q and q['id'])
    if ch in ('telegram', 'whatsapp'):
        from . import chatformat, messengers
        chat = str(msg.get('ConversationId') or '').split(':', 1)[-1]   # 'telegram:<id>' / 'whatsapp:<jid>'
        if not chat: raise RuntimeError('this chat message has no chat id to answer in')
        send = messengers.tg_send if ch == 'telegram' else messengers.wa_send
        connector_id = _source_connector_id(store, ch, chat)
        # A reply in the owner's name carries no Taskuary chrome, but a model wrote it and models
        # reach for markdown - and the person reading it is on the same WhatsApp that prints **
        # as punctuation and folds a long bubble behind "Read more". Spell it for the channel and
        # send it whole; the first piece is the reply, so its receipt is the one that answers.
        said = [p for p in chatformat.split(chatformat.render(body, ch, links=True)) if p.strip()] or [body]
        # ...and as a REPLY to the very line it answers (the owner, 2026-11-08: two answers in one chat, neither said which
        # message it was for): the first piece quotes it, so each reply quotes its own
        q = chat_quote(msg)
        kw = {'connector_id': connector_id} if connector_id else {}
        return _send_parts(lambda p: send(store, chat, p, **kw, **({'quote': q} if q and p is said[0] else {})), said)
    if ch == 'slack':
        from . import chatformat
        chat = str(msg.get('ConversationId') or '').split(':', 1)[-1]   # 'slack:<channel id>'
        if not chat: raise RuntimeError('this chat message has no channel id to answer in')
        try: thread = str((json.loads(msg.get('MailMetaJson') or '{}') or {}).get('thread') or '')
        except (ValueError, TypeError, AttributeError): thread = ''
        ts = thread or (ext.rsplit(':', 1)[-1] if ext.startswith('slack:') else '')  # 'slack:<channel>:<ts>' - or the thread it is a reply in
        connector_id = _source_connector_id(store, 'slack', chat)
        pieces = [p for p in chatformat.split(chatformat.render(body, 'slack', links=True), 3900) if p.strip()] or [body]
        return _send_parts(lambda p: send_slack(store, chat, p, connector_id, None if chat.startswith('D') else ts or None), pieces)
    if ch == 'imessage':
        from .imessage import send_text
        chat = str(msg.get('ConversationId') or '')[9:]                 # 'imessage:<chat guid>'
        if not chat: raise RuntimeError('this chat message has no chat id to answer in')
        connector_id = _source_connector_id(store, 'imessage', chat)
        return send_text(store, chat, body, connector_id) if connector_id else send_text(store, chat, body)
    if ch == 'discord':
        from . import chatformat
        from .devtools import discord_send
        chat = str(msg.get('ConversationId') or '').split(':', 1)[-1]   # 'discord:<channel_id>'
        if not chat: raise RuntimeError('this chat message has no channel id to answer in')
        connector_id = _source_connector_id(store, 'discord', chat)
        pieces = chatformat.split(body, 1900)
        if not pieces:
            raise RuntimeError("nothing to send")
        return _send_parts(lambda p: discord_send(store, chat, p, connector_id) if connector_id else discord_send(store, chat, p), pieces)
    if ch in CHAT_SERVERS:
        from . import chatservers
        chat = str(msg.get('ConversationId') or '').split(':', 1)[-1]   # '<type>:<room id>'
        if not chat: raise RuntimeError('this chat message has no room id to answer in')
        return chatservers.send(store, ch, chat, body, _source_connector_id(store, ch, chat))
    if ch == 'github':
        # the answer is a PUBLIC comment on the issue/PR - so it goes only with the owner's explicit say-so: his Send on its card (the owner,
        # 2026-11-25: "it should find a way around it" - a card switch over it left his Send dark and "Open the GitHub card" two presses away)
        # the CONVERSATION names the item bare ('gh:owner/repo#N'); the row's own id never is - the item is a revision
        # ('gh:owner/repo#N@<hash>', ingest.rev_id) and a comment 'gh:owner/repo#N:c<id>', so parsing it refused every reply (#205)
        ref = str(msg.get('ConversationId') or '') if str(msg.get('ConversationId') or '').startswith('gh:') else ext
        ref = re.sub(r'(?:@[0-9a-f]+|:c\d+)$', '', ref)
        repo, _, num = ref[3:].rpartition('#')
        if not (ref.startswith('gh:') and repo and num.isdigit()):
            raise RuntimeError('this github item carries no issue/PR reference to comment on')
        from .ci import _conn
        c = _conn(store, repo)
        from .github import comment_issue
        url = comment_issue(c['Secret'], repo, int(num), body)
        return {'channel': 'github', 'to': [f'{repo}#{num}'], 'url': url}
    if ch in INBOX_REPLY:
        from . import inboxes
        return inboxes.reply(store, msg, body)                          # on the item's own thread, through the card it came in on
    raise RuntimeError(f"nothing to answer on: {ch or 'unknown'} messages are read-only here")

