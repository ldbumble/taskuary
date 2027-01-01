"""A MESSAGE'S FILES AS THE PAGE DRAWS THEM: each attachment, and each document it links to - one shape for the panel's read of them
(/api/messages/{mid}/attachments) and for the chat's row of the message (chatlog), so the mail he opens is drawn whole at once."""
import re
from pathlib import Path

from . import config


def of_message(store, m: dict) -> list:
    "Message `m`'s files, then the documents it links to (linkdocs: what the last read found, never dialled out here)."
    from . import linkdocs
    return [att_row(a, is_mail(m)) for a in store.list_attachments(m['MessageId'])] + [doc_row(d) for d in linkdocs.of_message(store, m['MessageId'])]


# WHICH OF A MESSAGE'S FILES IS NOT ONE SENT, said once for every reader (the page, the task's files, read_message by either AI road): a
# picture inline in an EMAIL is its chrome - a signature's logo. A chat's photo is stored inline too and IS the message: listed to the page
# and hidden from read_message, a picture sent alone read "(no text - see the attachment)" over no attachment the agent could open.
def is_mail(m: dict) -> bool: return str(m.get('Channel') or 'email').lower() == 'email'
def chrome(a: dict, m: dict) -> bool: return bool(a.get('Inline')) and is_mail(m)
def sent(store, m: dict) -> list: return [a for a in store.list_attachments(m['MessageId']) or [] if not chrome(a, m)]


def att_row(a: dict, mail: bool = True) -> dict:
    """One attachment as the panel needs it: enough to decide whether to draw it or list it. `mail`: it rode in on an email, where
    a small inline picture is a signature's logo (Attachments.jsx chrome) - a chat's photo is marked inline too, and IS the message
    (the owner, 2026-10-29: a WhatsApp photo in an open message stood as a "JPG ...jpg 14 KB" chip to click)."""
    from . import outputs
    path = attachment_path(a['Path'])
    return {'id': a['AttachmentId'], 'name': a['Name'], 'content_type': att_type(a),
            'size': a['Size'], 'inline': bool(a['Inline']), 'saved': bool(a['Path']), 'mail': mail,
            # opened in place by the viewer an agent's file opens in (PublishedPages.Preview), told how here as that file is (outputs.preview_of)
            'preview': outputs.preview_of(path, a['Name']) if path else None,
            'is_image': (pic := att_type(a).startswith('image/')),
            **({'dims': d} if pic and path and (d := outputs.pixels(path)) else {}),       # ...its shape, the room it is drawn in before it loads
            # a voice note is meant to be PLAYED where you are reading it, not downloaded and
            # opened in something else - the panel draws a player for these (Attachments.jsx)
            'is_audio': att_type(a).startswith('audio/'),
            'url': f"/api/attachments/{a['AttachmentId']}" if a['Path'] else None}


def att_type(a: dict) -> str: return served_type(a.get('ContentType'), a.get('Name'))


# A FILE IS SERVED AS ONE TYPE WE NAME, NEVER A STORED STRING (red team F4): a mail's "image/png, text/html" went out verbatim, a browser
# read the last of the two and ran the attachment as a page on this origin - where the owner token is - and a CR/LF in it broke the response.
# What its name says leads (outputs.content_type); a name that says nothing takes the stored word only where it is one well-formed type
_MIME = re.compile(r'[a-z0-9][a-z0-9!#$&^_.+-]{0,63}/[a-z0-9][a-z0-9!#$&^_.+-]{0,63}')
def served_type(stored, name) -> str:
    from . import outputs
    if (by := outputs.content_type(str(name or ''))) != 'application/octet-stream': return by
    t = str(stored or '').split(';')[0].strip().lower()
    return t if _MIME.fullmatch(t) else 'application/octet-stream'


def attachment_path(raw: str):
    """The file on disk, if it is really one of ours. A Path column pointing outside
    ~/.taskuary/attachments would turn GET /api/attachments/:id into a local file read."""
    if not raw: return None
    # resolve() is INSIDE the try: a malformed stored path (embedded NUL, illegal chars)
    # raises right there, and that used to be a 500 where the honest answer is 404
    try:
        p, root = Path(raw).resolve(), (config.home() / 'attachments').resolve()
        if not p.is_relative_to(root) or not p.is_file(): return None
    except (OSError, ValueError):
        return None
    return p


def doc_row(d: dict) -> dict:
    """A document the message LINKS to, beside its files: name, kind and the address it opens - and what the last read found,
    from the cache (linkdocs.peek: drawing the row never dials out). `external_url` is the document's own address, never ours."""
    from . import linkdocs
    got = linkdocs.peek(d) or {}
    return {'id': d['id'], 'name': linkdocs.name_of(d, got), 'kind': d['label'], 'link': True, 'external_url': d['url'],
            'content_type': '', 'size': 0, 'inline': False, 'saved': False, 'is_image': False, 'is_audio': False, 'url': None,
            'read': 'text' in got, **({'note': got['note']} if got.get('note') else {}), **({'fix': got['fix']} if got.get('fix') else {}),
            **({'rows': got['total_rows']} if got.get('total_rows') is not None else {})}
