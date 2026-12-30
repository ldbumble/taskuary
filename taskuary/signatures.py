"""HIS EMAIL AND POST SIGNATURES (the owner, 2026-10-28: "It should use the default signature always (you can put that as a setting)";
2026-12-11: "email signs like posts").

One design: his saved signature is a FACT his agent is given (`told`, read into memory.of_task on every road). What the agent proposes is the
whole letter or post, the card shows exactly it, editable, and his press sends exactly the card - nothing signed, cut or swapped for the
draft by Taskuary (verdicts.decide; locked rule 11). Kept in Settings → Replies (and per mailbox, on its card: `save_mailbox`);
`responder.signature_for` reads the one that applies, else the mailbox's own sent mail's ending (`account`, `confident`), else his name.
`sign_replies` off: none told. Settings offers the one read off the sent mail once (`suggest`), never saved behind his back.

Neither provider puts the account's own signature on what Taskuary sends (Gmail's is added by its web and phone apps, not on SMTP; Outlook's
by the Outlook client, not on Graph's sendMail), so the text on the card is the whole of what leaves.
"""
import threading, time
import html
import re
from . import outbound


def animated_email(body, art):
    """Render only the exact footer approved on the card. No caller-supplied HTML or URLs."""
    if not isinstance(art, dict): return None
    pet, look, tone, footer = (art.get(k) for k in ('pet', 'look', 'tone', 'footer'))
    accents = {'lagoon': '#117577', 'grape': '#6844bf', 'cherry': '#c53847', 'honey': '#a96309', 'ocean': '#2168bd', 'rose': '#bc3879'}
    if not all(isinstance(v, str) for v in (pet, look, tone, footer)): return None
    if pet not in ('pip', 'miso', 'echo', 'fig', 'byte', 'dot') or tone not in accents: return None
    if look not in ('courier', 'royal', 'beanie', 'pilot', 'bloom', 'formal'): return None
    message, sep, rest = body.rpartition('\n\n' + footer)
    if not sep or rest or not message.strip() or not footer: return None
    lines = footer.split('\n')
    first = re.fullmatch(r'Prepared by (.+) · Taskuary AI assistant', lines[0])
    last = re.fullmatch(r'Drafted with (.+), my Taskuary AI assistant', lines[-1])
    if not first and not last: return None
    lead = first or len(lines) == 1
    title = (first or last).group(1) if lead else lines[0]
    details = ''.join(f'<div>{html.escape(line)}</div>' for line in (lines[1:] if first else lines[1:-1]))
    accent = accents[tone]
    brand = f'<a href="https://taskuary.com" style="color:{accent};text-decoration:underline">Taskuary</a>'
    prefix = '' if lead else f'Drafted with {html.escape(last.group(1))}, my '
    credit = f'{prefix}{brand} AI assistant'
    label = f'<div style="font-weight:600;color:{accent}">{credit}</div>'
    return ('<div style="white-space:pre-wrap">' + html.escape(message).replace('\n', '<br>') + '</div><br>'
            '<table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:collapse"><tr>'
            f'<td style="padding-right:12px"><img alt="" width="84" height="84" style="display:block;image-rendering:pixelated" '
            f'src="https://taskuary.com/email/{pet}/{look}-{tone}.gif"></td>'
            f'<td style="padding-left:14px;border-left:2px solid {accent};font:13px/19px Arial,sans-serif;color:#474960">'
            f'<div style="font-size:19px;line-height:24px;font-weight:700;color:#23233c">{html.escape(title)}</div>'
            + (label + details if lead else details + label) + '</td></tr></table>')

ON = 'sign_replies'
OFFERED = 'email_signature_offered'      # '1' once Settings has offered the one read off the sent mail: offered once, not every visit


def on(store) -> bool: return str(store.get_setting(ON, '1') or '1').strip().lower() not in ('0', 'false', 'off', 'no')


# HIS SAVED POST SIGNATURE IS A FACT HIS AGENT IS GIVEN (the owner, 2026-12-11; it was a part Taskuary put under every post, and asked for
# "Taskuary at the bottom" it fought that, doubled the footer and an X post was refused): Settings → Replies → Social post signature, offered
# beside the email one (told) - what the agent proposes is the whole post, and his press sends exactly what its card shows. Blank: nothing said.
POST = 'post_signature'
def post(store) -> str: return str(store.get_setting(POST) or '').strip()


def told(store) -> str:
    """HIS SAVED SIGNATURES ARE FACTS HIS AGENT IS GIVEN (the owner, 2026-12-11: "email signs like posts"): what the agent proposes is the whole
    letter or post, the card shows exactly it, and his press sends exactly what the card shows - nothing cut, nothing put on. Read into the one
    block every road hands its agent (memory.of_task). The email one only with Settings' "Sign every email" on."""
    flat = lambda t: ' / '.join(l.strip() for l in str(t or '').splitlines() if l.strip())
    sig = flat(store.get_setting('email_signature')) if on(store) else ''
    return '\n'.join([*([f'- his saved email signature: "{sig[:300]}"'] if sig else []),
                      *([f'- his saved post signature: "{ps[:300]}"'] if (ps := flat(post(store))) else [])])


SIG_LINES, SIG_WIDTH = 6, 70          # a sign-off block's shape: name, title, company, a phone, a line or two more
def shape(sig: str) -> str:
    "The signature block as it goes under an email, its lines as given - ValueError where it is no sign-off block."
    block = '\n'.join(l.strip() for l in str(sig or '').replace('\\n', '\n').strip().strip('"\'').splitlines() if l.strip())
    if not block: raise ValueError('say the signature, as it goes under an email')
    # ...AND ONLY A SIGN-OFF BLOCK IS ONE (round 4, 2026-11-22: "Training spend requires sign-off from Marcus Reed (...). Email signature: Alex."
    # became the signature under every email, the fact kept nowhere): a few short lines, by their shape - a sentence goes to memory instead
    lines = block.splitlines()
    if len(lines) > SIG_LINES or any(len(l) > SIG_WIDTH for l in lines):
        raise ValueError(f'not kept as the signature: a signature is the short block that goes under an email ("Best," then "Alex" on its own '
                         f'line) - at most {SIG_LINES} lines of {SIG_WIDTH} characters. Keep just that block with section signature, and any '
                         'other fact with remember in its own section')
    return block


def keep(store, sig: str, actor: str = 'owner') -> str:
    """HOW THE OWNER SIGNS, SAID TO ANY AGENT OR THE ASSISTANT, IS THE SAVED SIGNATURE (the walk, 2026-11-21: kept as a memory line, it never
    reached a card - the signer reads Settings' Email signature, not the memory): the block signature_for puts under every email, its lines
    as given ("Best,\nAlex"). The one it replaces is kept in the audit row."""
    block = shape(sig)
    was = str(store.get_setting('email_signature') or '')
    store.set_setting('email_signature', block, actor)
    store.audit('setting', 0, 'signature_kept', actor, detail={'before': was, 'after': block})
    return block


def suggest(store, mailbox: str = None) -> str:
    """The signature this mailbox's own sent mail ends with - read, never saved: the owner checks it before it goes on anything."""
    from .responder import learn_signature
    store.set_setting(OFFERED, '1', 'system')
    return learn_signature(store, mailbox=mailbox)


def overview(store) -> dict:
    """What Settings shows: the switch, the default, and - with more than one mailbox - each one's own (blank: the default)."""
    boxes = outbound.mailboxes(store)
    rows = []
    if len(boxes) > 1:
        for b in boxes: rows.append({'address': b['address'], 'card': b.get('card') or '', 'signature': outbound.card_signature(store, b['address'])})
    default = str(store.get_setting('email_signature') or '').strip()
    # ...and what each account signs with by itself while nothing here is set (account)
    accounts = [{'address': b['address'], 'signature': s} for b in boxes if (s := account(store, b['address']))]
    return {'on': on(store), 'default': default, 'mailboxes': rows, 'accounts': accounts,
            'offer': not default and not accounts and not any(r['signature'] for r in rows) and store.get_setting(OFFERED, '') != '1'}


def save_mailbox(store, address: str, sig: str) -> dict:
    """One mailbox's own signature, on the card that sends as it (outbound.card_signature reads it there)."""
    from .channels import _cfg
    box = outbound._box(store, address)
    if not box: raise ValueError(f'{address} is not a connected mailbox')
    c = store.get_connector(box['connector_id'])
    cfg = _cfg(c)
    per = dict(cfg.get('signatures') or {}) if isinstance(cfg.get('signatures'), dict) else {}
    per[box['address'].lower()] = str(sig or '').strip()
    store.merge_connector_config(box['connector_id'], {'signatures': per})
    return {'address': box['address'], 'signature': per[box['address'].lower()]}


# THE ACCOUNT'S OWN SIGNATURE (a user, approved 2026-11-02: "when sending a message, I want taskuary to use the signature that exists
# in the gmail (or whatever) account"): with no signature of the owner's own on the card or in Settings, the one the mailbox already
# signs with - read off its sent mail, used unasked only when plainly a signature (CONFIDENT), else it stays the offer Settings makes.
# Graph has no signature to give (mailboxSettings carries none), and Gmail's own signature setting is not read yet (the owner,
# 2026-11-02: the sent-mail part ships first). Held on the card a day (DAY), read again on the kept lists' clock (refresh_due), never per
# draft and never inside a page's read (2026-12-08: Settings' signature read Sent mail from Microsoft inside its request).
ACCOUNT = 'account_signature'            # card config: {address: {signature, source: sent, at}}
DAY, RETRY = 86400, 3600                 # read again after a day; a failed read again after an hour, the last good one kept meanwhile
CONFIDENT = (6, 0.6, 2)                  # mails read at least, share ending with it at least, lines at least
_LOCK = threading.Lock()


def _held(cfg, a): return cfg[ACCOUNT].get(a) if isinstance((cfg or {}).get(ACCOUNT), dict) else None


def account(store, mailbox) -> str:
    """The account's own signature for this mailbox, as held on its card - '' when it has none. A read: the held one, never read here
    (the sent-mail read is slow) - refresh_due reads it again."""
    from . import demo
    from .channels import _cfg
    box = outbound._box(store, mailbox)
    if not box or demo.enabled(): return ''
    held = _held(_cfg(store.get_connector(box['connector_id'])), box['address'].lower())
    return str((held or {}).get('signature') or '').strip()


def refresh_due(store) -> None:
    "Each mailbox's signature read again where it was never read or is a day old - on the kept lists' clock (keptlists)."
    from . import demo
    from .channels import _cfg
    if demo.enabled(): return
    for b in outbound.mailboxes(store):
        if not (box := outbound._box(store, b['address'])): continue
        held = _held(_cfg(store.get_connector(box['connector_id'])), box['address'].lower())
        if held is None or time.time() - float(held.get('at') or 0) > DAY:
            try: refresh(store, box)
            except Exception: pass            # asked again on the next pass; a draft never waits on it


def refresh(store, box) -> dict:
    """Read the mailbox's signature off its sent mail now and hold the answer on the card."""
    from .channels import _cfg
    a, ok = box['address'].lower(), True
    try: sig = confident(store, box['address'])
    except Exception: sig, ok = '', False
    with _LOCK:
        cfg = _cfg(store.get_connector(box['connector_id']) or {})
        # a read that failed keeps the last good one and is read again within the hour
        row = {'signature': sig, 'source': 'sent', 'at': time.time()} if ok else {**(_held(cfg, a) or {}), 'at': time.time() - DAY + RETRY}
        per = {**(cfg[ACCOUNT] if isinstance(cfg.get(ACCOUNT), dict) else {}), a: row}
        store.patch_connector_poll_state(box['connector_id'], config_set={ACCOUNT: per})
    return row


def confident(store, mailbox) -> str:
    """The closing lines this mailbox's sent mail shares, when they plainly ARE its signature - else ''. `suggest` offers any ending
    two mails share for the owner to check; used unasked it must end most of plenty of mail (CONFIDENT), be more than a sign-off
    word, carry the owner's own name, and not be a phone's "Sent from my iPhone"."""
    from .responder import signature_tail
    lines, n, read = signature_tail(store, mailbox=mailbox)
    least, share, rows = CONFIDENT
    if read < least or n < share * read or len(lines) < rows: return ''
    name, text = [w.lower() for w in str(store.get_setting('owner_name') or '').split() if len(w) > 1], '\n'.join(lines)
    if not any(w in text.lower() for w in name): return ''
    if any(l.lower().startswith(('sent from my', 'get outlook for', 'sent via')) for l in lines): return ''
    return text

