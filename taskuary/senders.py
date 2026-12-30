"""Is this someone the owner already deals with?

The one place a stranger's text turns into an agent on the owner's machine with nobody in
between is the coding agent's auto-start. Every comparable tool gates that on the SENDER -
OpenClaw pairs unknown DMs, Copilot ignores users without write access, and this codebase
already does it for GitHub (GH_AUTO) - and email had no such gate. Now it does: a first-time
sender outside the owner's own domains still gets triaged and filed, the task still lands on
the Board; only the automatic session start waits for the owner's click.

"First-time" cannot mean "first time in Taskuary's table": the table starts on the day the
mailbox was connected, and someone the owner has written to weekly for three years would look
like a stranger. So the deep check asks the mailbox itself - has the owner ever SENT this
address anything (Sent Items, one search) - and it runs only for the rare message that reaches
the auto-start decision, once per address: a verified hit is remembered (sender_trust).

The rules are the owner's to see and switch (Settings, PW-079..081): own domains, verified Sent
Items evidence, and chat channels inside a workspace the owner controls. "Has written before" is
NOT one of them - a stranger's own earlier mail, a historical import or a retry never turns them
into someone the owner deals with.
"""
import hashlib, json, re
from loguru import logger

from .projects import PUBLIC_MAIL
from .inboxes import TYPES as INBOXES, NAMES as INBOX_NAMES     # the helpdesks and newer trackers: items with an author, like the rest

_SENT_FOLDERS = ('[Gmail]/Sent Mail', 'Sent', 'Sent Items', 'INBOX.Sent', 'Sent Messages')


def _domain(addr: str) -> str: return (addr or '').rsplit('@', 1)[-1].strip().lower() if '@' in (addr or '') else ''


def own_domains(store) -> set:
    """The owner's domains: every connected mailbox, plus the owner's address in settings/SOUL.md."""
    ds = {_domain(s.get('Address')) for s in store.list_sources(active_only=False) if s.get('Channel') == 'email'}
    ds.add(_domain((store.owner() or {}).get('owner_email')))
    return ds - {''}


def trusted_orgs(store) -> list:
    """The organisations the owner said are theirs (Trust their organisation, 2026-10-22: "hit trust domain and then all users from
    that domain are good"): [{'domain', 'tenant'}] - a mail domain, and the Teams organisation it was learned with - or
    [{'team', 'name'}], a Slack workspace (Slack has no domains, 2026-10-26)."""
    try: v = json.loads(store.get_setting('trusted_orgs') or '[]')
    except (TypeError, ValueError): return []
    return [o for o in v if isinstance(o, dict)] if isinstance(v, list) else []


_ORG_KEYS = ('domain', 'tenant', 'team')

def org_of(store, domain: str = '', tenant: str = '', team: str = '') -> dict | None:
    "The trusted organisation this domain, Teams tenant or Slack workspace is, or None. A public mail domain is never one."
    want = {'domain': (domain or '').lower(), 'tenant': (tenant or '').lower(), 'team': team or ''}
    if want['domain'] in PUBLIC_MAIL: want['domain'] = ''
    return next((o for o in trusted_orgs(store) if any(v and o.get(k) == v for k, v in want.items())), None)




def sender_org(store, m: dict) -> dict:
    """Which organisation a stored line's sender is in, as far as can be told: {'domain', 'tenant'} by mail or Teams, {'team', 'name'}
    on Slack; {} when there is none to name - a public mail domain, a chat with no organisations (WhatsApp, Telegram...), or a
    Slack line recorded before its workspace was (2026-10-26): that one is judged per person, as it always was - no guessing."""
    from .ingest import CHAT_CHANNELS
    ch, meta = (m.get('Channel') or '').lower(), _chat_meta(m)
    if ch == 'slack': return {k: v for k, v in (('team', str(meta.get('team') or '')), ('name', str(meta.get('team_name') or ''))) if v} if meta.get('team') else {}
    if ch in CHAT_CHANNELS and ch != 'teams': return {}
    addr, tenant = str(m.get('FromEmail') or '').lower(), str(meta.get('tenant') or '')
    if ch == 'teams' and (not tenant or '@' not in addr):
        from .channels import teams_member
        got = teams_member(store, m.get('SourceName') or '', m.get('ConversationId') or '', addr)
        tenant, addr = tenant or got.get('tenant', ''), addr if '@' in addr else got.get('email', '')
    d = _domain(addr)
    return {k: v for k, v in (('domain', '' if d in PUBLIC_MAIL else d), ('tenant', tenant)) if v}


def trust_org(store, tid: int, actor: str, seen: str = '') -> dict:
    """The owner's word that the task's opener's whole organisation is theirs: its mail domain (and, from Teams, its tenant) - or its
    Slack workspace - joins trusted_orgs, and the task is vouched for. Raises ValueError when there is no organisation to name (a
    public mail domain, a sender nobody can place). `seen`: as raise_to's."""
    from . import origin
    m = whom(store, store.list_messages(tid), since(store.get_task(tid) or {}))
    if not m: raise ValueError('nobody else wrote on this task')
    if (ch := str(m.get('Channel') or '').lower()) in TRACKERS + ALERTS:          # a project's or an alert source's every item, from now on
        with store.one_write(): origin.raise_to(store, tid, 'trusted', actor, seen); store.remember_trust(ch, _place(m), 'you trust this source')
        return {'domain': '', 'tenant': '', 'name': str(m.get('SourceName') or '')}
    if not (o := sender_org(store, m)):
        d = _domain(m.get('FromEmail'))
        raise ValueError(f'{d} is a public mail service, so it cannot be trusted as one organisation - use Trust them' if d in PUBLIC_MAIL
                         else "Taskuary can't tell which organisation they are from - use Trust them")
    orgs = trusted_orgs(store)
    hit = next((x for x in orgs if any(o.get(k) and x.get(k) == o[k] for k in _ORG_KEYS)), None)
    if hit: hit.update({k: v for k, v in o.items() if v and not hit.get(k)})
    else: orgs.append(o)
    with store.one_write():
        store.set_setting('trusted_orgs', json.dumps(orgs), actor)
        origin.raise_to(store, tid, 'trusted', actor, seen)
    return {'domain': o.get('domain', ''), 'tenant': o.get('tenant', ''), **{k: o[k] for k in ('team', 'name') if o.get(k)}}


# WHO HE TRUSTED, AND TAKING IT BACK (the readiness review, 2026-11-14: one press trusted a sender for good, and nothing listed or undid it).
# Only his own word is listed - a Trust press, a vouch, an organisation; an address found in his Sent Items is known by that, not by a press.
OWNER_SAID = ('trusted by the owner', 'you vouched for them', 'you trust this source')

def _org_label(o: dict) -> str:
    return (f"everyone at {o['domain']}" if o.get('domain') else f"the Slack workspace {o.get('name') or o['team']}" if o.get('team')
            else 'their organisation on Teams')

UNVERIFIED = 'unverified:'      # ...before the mailbox: his Trust of an address whose mail there fails verification

def trusted(store) -> list:
    "[{kind: 'person' | 'org', key, label, via}] - every sender and organisation the owner trusted, newest first."
    ps = [{'kind': 'person', 'key': {'mailbox': r['Mailbox'], 'address': r['Address']}, 'label': r['Address'],
           'via': f"{r['Mailbox'][len(UNVERIFIED):]}, unverified mail too" if (r['Mailbox'] or '').startswith(UNVERIFIED) else
                  r['Mailbox'] if '@' in (r['Mailbox'] or '') else (r['Mailbox'] or '').capitalize(), 'at': r['CheckedAt']}
          for r in store.trusts(OWNER_SAID)]
    return ps + [{'kind': 'org', 'key': {k: o[k] for k in _ORG_KEYS if o.get(k)}, 'label': _org_label(o), 'via': ''} for o in trusted_orgs(store)]

def untrust(store, kind: str, key: dict, actor: str) -> bool:
    "Takes one trust back: their next message waits behind Trust again. Tasks already worked keep what they were vouched for."
    if kind == 'person': ok = store.forget_trust(key.get('mailbox') or '', key.get('address') or '')
    else:
        orgs = trusted_orgs(store); keep = [o for o in orgs if not any(key.get(k) and o.get(k) == key[k] for k in _ORG_KEYS)]
        if ok := len(keep) < len(orgs): store.set_setting('trusted_orgs', json.dumps(keep), actor)
    if ok: store.audit('trust', 0, 'untrust', actor, detail={'kind': kind, **key})
    return ok


def trust_offer(store, tid: int, msgs=None) -> dict | None:
    """The two presses that lift a stranger's hold, worded for the channel (the owner, 2026-10-26: "we should have button on untrusted
    user to either trust user or trust domain and then we won't have issue again"): {'person': 'Trust Erin', 'org': 'Trust everyone at
    vendor.example' | 'Trust <workspace>' | None} - no organisation button where there is none to name, rather than one that fails."""
    t = store.get_task(tid) or {}; held = start_held(t)
    m = whom(store, store.list_messages(tid) if msgs is None else msgs, since(t), held=held)
    # ...a machine's mail names nobody to vouch for (can_hold): a no-reply invoice's task starts on his press, never on a Trust of its address
    # - unless its own start was held for that sender: then the Trust is its way on
    if not m or (m.get('Channel') == 'email' and not can_hold(m, held)): return None
    meta, ch = _chat_meta(m), (m.get('Channel') or '').lower()
    if ch == 'github': return {'person': 'Trust this task', 'org': None}
    if ch in ALERTS: return {'person': 'Trust alerts from this source', 'org': None}
    from .triage import person_name
    from .waiton import person
    if ch in TRACKERS:
        n, org = person_name(m.get('FromName')).split(), f"Trust everyone from {str(m.get('SourceName') or 'this project')[:60]}"
        return {'person': f'Trust {n[0]}' if n and _author(m) else org, 'org': org if _author(m) else None}
    # a Slack line's name is a user id (U0...): its profile's real name when the poller recorded one, else "them"
    # ...and the name as the person is called (waiton.person): Outlook's "Blake, Erin at Vendor" read "Trust Blake," (the owner, 2026-11-25)
    # ...and a system is no person to call by name (walk 28 J7: "Vendor Developer Portal" read "Trust Vendor"): who is a person is triage's
    # stored class (categories.automated), never read off the name
    from .categories import automated
    words = [] if automated(m) else (person_name(meta['name']) if meta.get('name') else '' if ch == 'slack' else person(m, store)).split()
    first = words[0] if words else ''
    # a From that failed verification may be forged: vouching for the person is the owner's call, a whole organisation never rides on it
    o = {} if auth(m) == 'fail' else sender_org(store, m)
    org = (f"Trust {o['name']}" if o.get('name') else 'Trust their Slack workspace') if o.get('team') else \
          f"Trust everyone at {o['domain']}" if o.get('domain') else 'Trust their organisation on Teams' if o.get('tenant') else None
    return {'person': f'Trust {first}' if first else 'Trust this sender' if automated(m) else 'Trust them', 'org': org}


def own_addresses(store) -> set:
    """The owner's exact addresses: every connected mailbox and the owner address in settings/SOUL.md."""
    xs = {(s.get('Address') or '').strip().lower() for s in store.list_sources(active_only=False) if s.get('Channel') == 'email'}
    xs.add(((store.owner() or {}).get('owner_email') or '').strip().lower())
    return {x for x in xs if '@' in x}


def auth(msg: dict) -> str:
    "The From verification ingest recorded (mailauth.verdict): on the msg dict, its mail_meta, or a row's MailMetaJson."
    if msg.get('auth'): return msg['auth']
    meta = msg.get('mail_meta')
    if not isinstance(meta, dict):
        try: meta = json.loads(msg.get('MailMetaJson') or 'null')
        except (TypeError, ValueError): meta = None
    return (meta.get('auth') if isinstance(meta, dict) else None) or 'none'


SIGNIN_MINUTES = 30
_VERIFIED = {'pass': 'pass - the receiving mail server verified the From domain (DMARC/DKIM)',
             'fail': 'FAILED - the receiving mail server could not verify the From domain: it may be forged'}


from .mailauth import org_domain


def sender_check(store, msg: dict, now=None) -> dict:
    """The FACTS a scam is weighed on, for triage - never a verdict (the owner, 2026-11-01: "it's not a scam but real"). A sign-in link
    they had just asked for, from the AI tool they were signing back in to, read "Looks like a scam aimed at you": the model saw an address,
    a subject and a body that opened with the mail client's "you don't often get email from" and the company's outside-sender notice, and
    nothing that said whether the From was genuine or a service the owner uses. So it is told: whether the receiving server verified the
    From (mailauth), how much earlier mail came from that organisation's domain that was never read as danger (a look-alike has none), the
    AI tools set up here, and a sign-in the owner started here in the last half hour. Mail only; {} for anything else."""
    dom = _domain(msg.get('from_email'))
    if (msg.get('channel') or 'email') != 'email' or not dom: return {}
    org, out = org_domain(dom), {'from_domain': dom}
    if (v := auth(msg)) in _VERIFIED: out['from_verified'] = _VERIFIED[v]
    else: out['from_verified'] = 'not checked - the mail carried no verification result'
    try:
        r = store._one("SELECT COUNT(*) n FROM message WHERE (lower(FromEmail) LIKE ? OR lower(FromEmail) LIKE ?) AND IFNULL(Danger,'')='' "
                       "AND IFNULL(ExternalId,'')<>?", (f'%@{org}', f'%.{org}', msg.get('external_id') or ''))
        out['earlier_mail_from_this_organisation'] = int((r or {}).get('n') or 0)
    except Exception as e: logger.debug(f'sender check: history unread - {e}')
    try:
        from . import config
        if (tools := sorted(config.load().get('cli_connections') or {})): out['ai_tools_set_up_here'] = tools
    except Exception as e: logger.debug(f'sender check: tools unread - {e}')
    from datetime import datetime, timedelta
    now = now or datetime.now()
    try:
        since = (now - timedelta(minutes=SIGNIN_MINUTES)).isoformat(sep=' ', timespec='seconds')
        if (a := next((a for a in store.audit_since(since) if a.get('Action') == 'cli_setup'), None)):
            d = json.loads(a.get('Detail') or '{}') or {}
            from .timewords import ago
            when = ago(a['CreatedAt'], now, long=True)
            out['owner_started_a_sign_in'] = ', '.join(x for x in (d.get('name') or 'an AI tool', when, 'in Taskuary') if x)
    except Exception as e: logger.debug(f'sender check: sign-ins unread - {e}')
    return out


# THE SENTENCE IS THE ANSWER. These were fragments pasted after a colon - "assistant did not start: a member of a
# whatsapp chat you have not talked with one-to-one." - read on a task page by an owner who could not tell who, which
# chat or what to do (2026-10-16). Each is now a whole sentence naming the person and the channel; the caller adds what
# the owner can do next, and an allow-sentence reads after "Starting by itself:".
class Said(str):
    """A trust verdict's sentence. `.stranger` marks the first-time-sender rule, which ingest tags as a hold - by flag, not by its words;
    `.unverified`: the hold is the mail server's, which could not vouch for the From (origin.hold says so)."""
    stranger = unverified = False

def _said(text: str, stranger: bool = False, unverified: bool = False) -> Said:
    s = Said(text); s.stranger, s.unverified = stranger, unverified
    return s

_CH = {'whatsapp': 'WhatsApp', 'imessage': 'iMessage', 'google_chat': 'Google Chat', 'rocketchat': 'Rocket.Chat', **INBOX_NAMES}
def channel_name(ch) -> str: ch = str(ch or ''); return _CH.get(ch.lower(), ch[:1].upper() + ch[1:])
NOBODY = 'so no agent starts on their words by itself'


def _person(msg: dict, addr: str = '') -> str:
    "'Erin Blake (erin@vendor.example)', else the address - whoever the message says wrote it."
    from .triage import person_name
    name = person_name(msg.get('from_name')) or ' '.join(str(msg.get('from_name') or '').split())
    if name and '@' not in name: return f'{name} ({addr})' if addr else name
    return addr or name or 'This sender'


def known(store, msg: dict, exclude_mid=None, deep: bool = False, memo: dict = None) -> tuple:
    """(may this message start a worker unattended, why): its sender (_known), then whose words and attachments ride in a mail
    (outsider) - a colleague's forward of an outsider's text is the outsider's where triage flagged it, or never read it."""
    ok, why = _known(store, msg, exclude_mid, deep, memo)
    if not ok or str(msg.get('channel') or '') != 'email' or not (o := outsider(store, msg, memo, deep, exclude_mid)): return ok, why
    return False, o['said']


# AN UNVERIFIED FROM IS NOBODY HE KNOWS UNTIL HE SAYS SO (M1, 2026-11-08): a 'none' verdict - a domain with no DMARC record, a mail no check
# vouched for - fell through to the address rules, so a forged From of a past correspondent started a full agent. On a mailbox whose
# server does verify (it has stamped a pass or a fail here before), a 'none' from someone he only wrote to is a stranger's: the task is
# held with its one Trust press, and that press is the proof (walk 19: a second gate after Trust started nothing and said nothing).
def verifies(store, mailbox: str, memo: dict = None) -> bool:
    "Has this mailbox's server ever stamped a verdict on mail here (mailauth)?"
    if memo is not None and ('verifies', mailbox) in memo: return memo[('verifies', mailbox)]
    v = bool(mailbox) and store._one("SELECT 1 x FROM message WHERE lower(SourceName)=lower(?) AND Channel='email' "
                                     "AND json_extract(MailMetaJson, '$.auth') IN ('pass', 'fail') LIMIT 1", (mailbox,)) is not None
    if memo is not None: memo[('verifies', mailbox)] = v
    return v


def _known(store, msg: dict, exclude_mid=None, deep: bool = False, memo: dict = None) -> tuple:
    """(may this sender start a worker unattended, why). Three rules, each a Settings switch (PW-079
    to PW-081): a chat person the owner talks with (or a workspace item); the owner's own domains; and
    verified SENT evidence that THIS mailbox wrote to the exact address - what the store already
    holds, a hit remembered from an earlier lookup, and (deep) the mail server's own Sent Items,
    asked once per address. Prior incoming mail is never trust: a stranger's second message is a
    stranger's message. A lookup that fails is not proof either way and is said as such. `memo`: one dict across one task's messages
    (origin.of_task) - the settings and each person's history are read once, not once a line (store._witnessed)."""
    cfg = store.get_settings() if memo is None else memo.get('cfg') or memo.setdefault('cfg', store.get_settings())
    on = lambda k: cfg.get(k, '1') == '1'
    from .store import OWN_CHANNELS
    ch = msg.get('channel') or ''
    if ch in OWN_CHANNELS:                                                                # X3: never "a chat you control"
        return True, _said('Taskuary wrote this report.' if ch == 'report' else 'Taskuary wrote this.')
    from .ingest import CHAT_CHANNELS
    if ch.lower() in CHAT_CHANNELS: return _chat_known(store, msg, ch.lower(), exclude_mid, on('trust_non_email'), memo)
    if ch in ALERTS or ch in TRACKERS: return _item_known(store, msg, ch, on('trust_trackers'), memo)
    # a calendar, a cloud or billing feed or the local API is the owner's own system, not a room of people - GitHub has its own gate (GH_AUTO)
    if ch != 'email':
        return (True, _said(f'It came from {channel_name(ch) or "a workspace"}, a workspace you control.')) if on('trust_non_email') else \
               (False, _said(f'Starting an agent from {channel_name(ch) or "this channel"} is switched off in Settings, {NOBODY}.'))
    addr = (msg.get('from_email') or '').strip().lower()
    if not addr or '@' not in addr: return False, _said('This message has no sender address, so no agent starts on it by itself.')
    who = _person(msg, addr)
    # before any rule that reads the address: a forged From would otherwise borrow a colleague's trust, or the owner's own
    if auth(msg) == 'fail':
        # ...HIS PRESS ON SUCH A MAIL STANDS ON EVERY TASK (the owner, 2026-12-28: "any time you hit trust it should work for all chats/tasks of
        # course"): an accounting system's reports, sent as a colleague, asked for Trust again each month. Kept apart from a Trust pressed on a
        # verified mail (UNVERIFIED), which never lets a forged one in. `task:`: the presses kept before that day, one task each
        if any(_vouched(store, k, addr, memo) in OWNER_SAID for k in (UNVERIFIED + (msg.get('source_name') or '').strip().lower(), f"task:{msg.get('task_id')}")):
            return True, _said(f'You vouched for {who}, though their mail fails sender verification.')
        return False, _said(f'{addr} failed sender verification (DMARC/DKIM), so the From address may be forged and no agent starts on it by itself.', True, True)
    # ...the owner's addresses and domains read once across a memo's lines, as its settings are
    once = (lambda k, f: f()) if memo is None else (lambda k, f: memo[k] if k in memo else memo.setdefault(k, f()))
    # ...HIS ADDRESS AND HIS DOMAIN ARE HIS ONLY ON THE RECEIVING SERVER'S WORD (the red team, 2026-11-24, F3): a From typed as his own domain,
    # with no DMARC or an unverified pass, ran its task with his full power. Unverified it is anyone's until he says so - his press, or his
    # trust in the organisation; a public mail domain is everybody's (an owner on gmail.com made every stranger there 'your own domain')
    if addr in once('own', lambda: own_addresses(store)) or _domain(addr) in once('domains', lambda: own_domains(store)) - PUBLIC_MAIL:
        if auth(msg) != 'pass':
            if _vouched(store, (msg.get('source_name') or '').strip().lower(), addr, memo) == 'you vouched for them': return True, _said(f'You vouched for {who}.')
            if (o := org_of(store, _domain(addr))): return True, _said(f"Everyone at {o.get('domain') or _domain(addr)} is trusted - you said so.")
            return False, _said(f'{who} writes from your own domain, but the mail server did not verify that they sent it (no DMARC or DKIM '
                                f'pass), {NOBODY}.', True, True)
        if addr in once('own', lambda: own_addresses(store)): return True, _said('It came from your own address.')
        return (True, _said(f'{addr} is on your own domain.')) if on('trust_own_domain') else \
               (False, _said(f'{who} is on your own domain, but trusting your own domain is switched off in Settings, {NOBODY}.'))
    if (o := org_of(store, _domain(addr))):
        return True, _said(f"Everyone at {o.get('domain') or _domain(addr)} is trusted - you said so.")
    mailbox = (msg.get('source_name') or '').strip().lower()
    if (r := _vouched(store, mailbox, addr, memo)) in OWNER_SAID: return True, _said(f'You vouched for {who}.')      # his press: proof enough
    if not on('trust_sent_history'):
        return False, _said(f'{who} is new here, and checking your Sent Items for people you know is switched off in Settings, {NOBODY}.', True)
    sent = _said(f'You have written to {addr} before - it is in your Sent Items.')
    if not r and store.wrote_to_locally(mailbox, addr, exclude_mid, memo=memo): r, sent = True, _said(f'You have written to {addr} before.')
    if not r and deep:
        try: r = wrote_to(store, mailbox, addr)
        except Exception as e:
            logger.warning(f'could not check Sent Items of {mailbox} for {addr}: {e}')
            return False, _said(f'Taskuary could not check the Sent Items of {mailbox or "this mailbox"} ({str(e)[:120]}), '
                                f'so it cannot tell whether you know {who}, and no agent starts on their words by itself.')
        if r: store.remember_trust(mailbox, addr, 'in your Sent Items')
    if not r: return False, _said(f'{who} is not on your domain and you have never written to them, {NOBODY}.', True)
    if auth(msg) == 'none' and verifies(store, mailbox, memo):
        return False, _said(f'The mail server could not verify that {who} sent this (no DMARC or DKIM pass), {NOBODY}.', True, True)
    return True, sent


def _vouched(store, where: str, who: str, memo: dict = None):
    "store.trusted_sender, read once per person across one task's lines when a memo is handed in (known)."
    if memo is None: return store.trusted_sender(where, who)
    k = ('vouched', str(where or '').lower(), str(who or '').lower())
    if k not in memo: memo[k] = store.trusted_sender(where, who)
    return memo[k]


def chat_key(msg: dict) -> str:
    "ingest._who's key for a chat sender, from a DB row or an ingest dict: their address or chat id, else their name."
    return str(msg.get('FromEmail') or msg.get('from_email') or msg.get('FromName') or msg.get('from_name') or '').strip().lower()


def _is_own(msg: dict) -> bool:
    "The owner's own line as channels.ingest_own_message stores it (X1): set by code. A display name of 'You' is anyone's."
    return (msg.get('Direction') or msg.get('direction')) == 'out' or (msg.get('Status') or msg.get('status')) == 'context'


def _chat_meta(msg: dict) -> dict:
    "What the poller recorded about a chat line: an ingest dict's mail_meta, or a stored row's MailMetaJson."
    meta = msg.get('mail_meta')
    if not isinstance(meta, dict):
        try: meta = json.loads(msg.get('MailMetaJson') or 'null')
        except (TypeError, ValueError): meta = None
    return meta if isinstance(meta, dict) else {}


def chat_aliases(msg: dict) -> tuple:
    """The same person's other platform id, as the poller recorded it (MailMetaJson 'alias'): WhatsApp names one person by
    phone in a direct chat and by LID in a group, and the two must not read as two people."""
    a = str(_chat_meta(msg).get('alias') or '').strip().lower()
    return (a,) if a else ()


def _teams_org(store, msg: dict, who: str, vouched: list) -> bool:
    "Is this Teams sender staff of the owner's own organisation? (senders._chat_known)"
    from .channels import ORG_REASON, teams_org
    meta, acct = _chat_meta(msg), str(msg.get('source_name') or msg.get('SourceName') or '')
    if meta.get('internal') or ORG_REASON in vouched: return True
    if _domain(who) in (own_domains(store) | {_domain(acct)}) - PUBLIC_MAIL - {''}: return True
    return 'internal' not in meta and bool(teams_org(store, acct, who))


def _slack_own(store, msg: dict, team: str) -> bool:
    """Is this Slack workspace the owner's own? The poller's word at ingest ('internal'), else - it could not ask auth.test then -
    any Slack connection's own workspace as kept since (channels.slack_own_team)."""
    meta = _chat_meta(msg)
    if 'internal' in meta: return bool(meta['internal'])
    for c in store.connectors_by_type('slack') or []:
        try: own = json.loads(c.get('ConfigJson') or '{}').get('team_id')
        except (TypeError, ValueError): own = None
        if own and own == team: return True
    return False


ORG_TRUST = 'at an organisation you trust'

def _teams_trusted_org(store, msg: dict, who: str, vouched: list) -> dict | None:
    "The trusted organisation a Teams sender is in (trust_org) - asked of the chat's members once per person, then remembered."
    if not trusted_orgs(store): return None
    if ORG_TRUST in vouched: return {'domain': ''}
    if (o := org_of(store, _domain(who), _chat_meta(msg).get('tenant'))) is not None: return o
    from .channels import teams_member
    got = teams_member(store, str(msg.get('source_name') or msg.get('SourceName') or ''),
                       str(msg.get('conversation_id') or msg.get('ConversationId') or ''), who)
    o = org_of(store, _domain(got.get('email')), got.get('tenant'))
    if o is not None: store.remember_trust('teams', who, ORG_TRUST)
    return o


def _chat_known(store, msg: dict, ch: str, exclude_mid, on: bool, memo: dict = None) -> tuple:
    """A chat is trusted per PERSON, not per room: anyone in a connected group chat could start an agent with full
    permissions. The owner's own line; someone the owner has talked with one-to-one in this channel, or answered (their
    line, then the owner's, in any of its chats - store.talked_with); or someone the owner vouched for (release, Trust this
    task). Being in a room the owner is in counts for nothing. Switched off, only the owner."""
    if _is_own(msg): return True, _said('These are your own words.')
    who, room, alias = chat_key(msg), channel_name(ch), chat_aliases(msg)
    name = ' '.join(str(msg.get('from_name') or msg.get('FromName') or '').split()) or who
    if not on: return False, _said(f'{name or "Someone"} wrote in {room}, where only your own messages start an agent by themselves (Settings).')
    if not who: return False, _said(f'Nobody can tell who wrote this in {room}, so no agent starts on it by itself.')
    vouched = [r for k in (who, *alias) if (r := _vouched(store, ch, k, memo))]
    # TEAMS IS INTERNAL (the owner, 2026-10-21: "Teams should be always safe since it's internal"): a colleague in the owner's own
    # organisation needs no history - the directory's word, recorded at ingest or remembered per person (channels.ORG_REASON), or
    # an address on the owner's own domain or the Teams account's. A line recorded before anyone could tell (no 'internal': Graph
    # refused the lookup, or it predates 0.3.9.15) is resolved now, once per person (channels.teams_org). A guest or a
    # federated user from another organisation is judged like any chat sender.
    if ch == 'teams' and _teams_org(store, msg, who, vouched): return True, _said(f'{name} is in your own organisation on Teams.')
    if ch == 'teams' and (o := _teams_trusted_org(store, msg, who, vouched)):
        return True, _said(f"{name} is at {o.get('domain') or 'an organisation'} you trust.")
    # SLACK HAS NO DOMAINS (the owner chose, 2026-10-26): a member of the owner's own workspace is known like Teams' own organisation;
    # a guest or a Slack Connect sender from another company (another user_team) is judged per person, and Trust their organisation
    # names their workspace. A line recorded before the workspace was (no 'team') is judged per person, as it always was.
    if ch == 'slack' and (team := str(_chat_meta(msg).get('team') or '')):
        if _slack_own(store, msg, team): return True, _said(f'{name} is in your own Slack workspace.')
        if (o := org_of(store, team=team)): return True, _said(f"{name} is in {o.get('name') or 'a Slack workspace'}, a workspace you trust.")
    if vouched: return True, _said(f'You vouched for {name}.')
    how = store.talked_with(ch, who, exclude_mid, alias, memo=memo)
    # A TEAMS SENDER'S HISTORY BEFORE THEIR ID (2026-10-26, the owner: "we have talked to this person a million times"): until
    # 2026-10-14 a Teams sender the directory could not place - a colleague in a sister tenant - was stored with no address, so
    # their lines are keyed by display name; since then by Graph id, which none of those lines carry, and weeks of answers in a
    # group chat read "you haven't answered them". Their name is matched to those name-keyed lines - and only in THIS
    # conversation, so copying a colleague's name elsewhere borrows nothing (the reason the id replaced the name).
    conv = str(msg.get('conversation_id') or msg.get('ConversationId') or '')
    if not how and ch == 'teams' and who.startswith('teams:') and name and name.lower() != who and conv:
        how = store.talked_with(ch, who, exclude_mid, (*alias, name), conversation=conv, memo=memo)
    if how == 'dm': return True, _said(f'You talk with {name} one-to-one on {room}.')
    if how == 'answered': return True, _said(f'You have answered {name} on {room} before.')
    return False, _said(f"{name} wrote in {room}, and you haven't talked with them one-to-one or answered them there, {NOBODY}.", True)


def vouch(store, rows) -> None:
    for where, who, _ in vouches(store, rows): _keep(store, where, who)
def vouches(store, rows) -> list:
    """The owner's say-so for EVERY person who wrote on the task so far, and every outsider a mail of theirs forwards: remembered per channel
    and person, so their later lines - here and on their next tasks - are never held again (the owner, 2026-12-09: "i click it and then it
    comes back again. it's not sticking" - a press remembered one person, and the colleague on CC held the thread on their next reply). Only
    someone who never wrote on it before his press arrives a stranger. -> [(where, who, their name)]: what the press keeps, and what a card says of it before."""
    from .ingest import CHAT_CHANNELS, is_ours
    out = []
    for m in rows:
        if is_ours(m): continue
        ch, d, name = (m.get('Channel') or '').lower(), row_msg(m), str(m.get('FromName') or m.get('FromEmail') or '')
        if ch == 'email' and (o := outsider(store, d, mid=m.get('MessageId'))) and '@' in (o['addr'] or ''): out.append((m.get('SourceName') or '', o['addr'], o['addr']))
        if _known(store, d, m.get('MessageId'))[0]: continue                    # ...a sender known by a stronger proof needs no press kept
        if ch in CHAT_CHANNELS and (who := chat_key(m)): out.append((ch, who, name))
        # a tracker's author, else (no author to name) its project; an alert's source - never "everyone who can raise an alert"
        elif ch in TRACKERS + ALERTS: out.append((ch, (ch in TRACKERS and _author(m)) or _place(m), name))
        # ...a mail sender per mailbox, like the Sent Items hit. A From that failed verification may be forged: kept as that (known)
        elif ch == 'email' and '@' in (addr := str(m.get('FromEmail') or '')):
            out.append((('' if auth(m) != 'fail' else UNVERIFIED) + (m.get('SourceName') or '').strip(), addr, name))
    return out

def _keep(store, where: str, who: str):
    if store.trusted_sender(where, who) not in OWNER_SAID: store.remember_trust(where, who, 'you vouched for them')


# ── TRACKERS AND ALERTS: WHO WROTE THE ITEM (H2, the owner 2026-11-08) ─────────────────────────────────────────────────────────
# Every tracker and alert was "a workspace you control" - but anyone can open an issue on a public GitLab project, a portal customer
# files a Jira Service Management ticket, and anyone who can make the owner's site throw an error writes a Sentry alert. A tracker
# item is trusted when its poller recorded the author as a member of that project (mail_meta 'member', read off the connector's own
# payload: devtools/pm); no author, or one who is not a member, is a stranger's. An alert is ALWAYS a stranger's text until the owner
# trusts that source. The owner's presses (vouch, trust_org) are remembered per channel: the author ('<ch>:<id>'), or the project /
# alert source ('project:<name>').
TRACKERS = ('gitlab', 'jira', 'linear', 'asana', 'monday', 'clickup', 'todoist', 'azdo', 'trello', 'notion', 'meeting', *INBOXES)
ALERTS = ('sentry', 'pagerduty')

def _author(m: dict) -> str: return str(_chat_meta(m).get('author') or '').lower()
def _place(m: dict) -> str: return f"project:{str(m.get('SourceName') or m.get('source_name') or '').strip().lower()}"

def _item_known(store, msg: dict, ch: str, on: bool, memo: dict = None) -> tuple:
    room, src = channel_name(ch), str(msg.get('source_name') or msg.get('SourceName') or '') or 'this source'
    name = ' '.join(str(msg.get('from_name') or msg.get('FromName') or '').split()) or 'Someone'
    if _vouched(store, ch, _place(msg), memo): return True, _said(f'You trust everything from {src} on {room}.')
    if ch in ALERTS:
        return False, _said(f"{room} alerts carry text anyone can trigger (an error's message, a page's address), so they are a "
                            f"stranger's words until you trust alerts from {src}, {NOBODY}.", True)
    if ch == 'meeting': return _room_known(store, msg, src, on, memo)
    if (a := _author(msg)) and _vouched(store, ch, a, memo): return True, _said(f'You vouched for {name}.')
    if not on: return False, _said(f'Starting an agent from {room} is switched off in Settings, {NOBODY}.')
    if _chat_meta(msg).get('member') is True: return True, _said(f'{name} is a member of {src} on {room}.')
    if not a: return False, _said(f"{room} does not say who wrote this item on {src}, so it is a stranger's until you trust {src}, {NOBODY}.", True)
    return False, _said(f'{name} is not a member of {src} on {room}, {NOBODY}.', True)


def _room_known(store, msg: dict, src: str, on: bool, memo: dict = None) -> tuple:
    """A MEETING IS EVERYBODY'S WORDS (meetings.py): it is trusted where each one invited (mail_meta 'people', the vendor's own list) is somebody
    he deals with - by the mail rules, from any mailbox of his. One outsider, or a card that names nobody, waits for his Trust."""
    if not on: return False, _said(f'Starting an agent from meetings is switched off in Settings, {NOBODY}.')
    who = [(n, a) for n, a in _chat_meta(msg).get('people') or []]
    if not who: return False, _said(f"{src} do not say who was there, so a transcript is a stranger's words until you trust them, {NOBODY}.", True)
    boxes = sorted({s['Address'] for s in store.list_sources(active_only=False) if s.get('Channel') == 'email' and s.get('Address')}) or ['']
    ok = lambda a: '@' in (a or '') and any(_known(store, {'channel': 'email', 'from_email': a, 'source_name': b, 'auth': 'pass'}, memo=memo)[0] for b in boxes)
    if not (out := [n or a for n, a in who if not ok(a)]): return True, _said('Everyone in this meeting is somebody you work with.')
    return False, _said(f"{', '.join(out[:3])}{f' and {len(out) - 3} more' if len(out) > 3 else ''} {'was' if len(out) == 1 else 'were'} invited to this meeting "
                        f"and {'is' if len(out) == 1 else 'are'} not on your domain, nor anyone you have written to, {NOBODY}.", True)


# ── WHOSE WORDS ARE IN A MAIL (H1, the owner 2026-11-08) ──────────────────────────────────────────────────────────────────────────
# Trust was decided by who SENT a mail, so an outsider's text forwarded by a colleague - or quoted under their one-line reply - ran on
# a full-power agent. It is read from the mail's own STRUCTURE, by code: the header block a client writes above a forward or a quote
# (From: with Sent:/To:/Subject: under it, "On ... <addr> wrote:"), a mail attached whole (mail_meta 'attached'), and the attachments
# a forward carries. Never a model and never a list of words in the text: injected text could talk a model into trusting it. A mail
# that is mostly a quoted or forwarded block whose author is not someone the owner deals with - or whose author cannot be read - is
# that author's; so is one carrying attachments under an outsider's header, or a mail attached whole by an outsider. A fake header
# planted in the text can only make a mail stricter: the outermost block is the forwarder's own client's.
# ...BUT A MAIL FROM SOMEONE HE TRUSTS IS TRUSTED, WHAT IT FORWARDS INCLUDED (the owner, 2026-12-18: a colleague forwarded an outside firm's
# analysis with his own ask on top, and the task was held for the outside author under a line saying nothing in it tries to steer the agent):
# where triage read the mail on its way in and found nothing aimed at the agent (read_clean), nobody rides in it. One it flagged, or one it
# never read, is its outside author's as before.
def read_clean(store, msg: dict, mid=None, memo: dict = None) -> bool:
    """Did triage read this mail for words that steer an AI, and find none? Its reading on the way in (ingest: `_danger`, `_danger_read`), else
    what is stored of it (message.Danger aimed at the agent; its route's verdict `danger_read`). Never read is not clean."""
    if msg.get('_danger'): return False
    if msg.get('_danger_read') is True: return True
    if not mid: return False
    if memo is not None and ('clean', mid) in memo: return memo[('clean', mid)]
    r = store._one("SELECT m.Danger, m.DangerAim, EXISTS(SELECT 1 FROM route r WHERE r.MessageId=m.MessageId AND "
                   "CASE WHEN json_valid(r.VerdictJson) THEN json_extract(r.VerdictJson, '$.danger_read') END = 1) seen "
                   "FROM message m WHERE m.MessageId=?", (int(mid),)) or {}
    ok = bool(r.get('seen')) and not steers(r)
    if memo is not None: memo[('clean', mid)] = ok
    return ok

_HDR = re.compile(r'^[\s>]*(from|sent|date|to|cc|subject):[ \t]*(.*)$', re.I)
_WROTE = re.compile(r'^[\s>]*on\s[^\n]{4,200}(?:\n[\s>]*[^\n]{0,120})?\bwrote:[ \t]*$', re.I | re.M)
_ADDR = re.compile(r'[\w.+%-]+@[\w-]+(?:\.[\w-]+)+')

def _who_of(v: str) -> tuple:
    "(name, address) off one header value: 'Erin Blake <erin@vendor.example>', 'Blake, Erin [mailto:...]', a bare name or address."
    a = m[0].lower() if (m := _ADDR.search(v or '')) else ''
    n = re.sub(r'\s*[<\[(].*$', '', v or '').strip(' "\'\t')
    return ('' if '@' in n else n), a

def quoted_authors(text: str) -> list:
    "Every (name, address) a client's header block or attribution line names in this text, once each."
    ls, out = str(text or '').splitlines(), []
    for i, l in enumerate(ls):
        if (m := _HDR.match(l)) and m[1].lower() == 'from' and any(_HDR.match(x) for x in ls[i + 1:i + 4]): out.append(_who_of(m[2]))
    # an attribution with no address (Apple Mail: "On Nov 10, 2026, at 9:14 AM, Alex Doyle wrote:") names its author after the last comma;
    # that name is only ever looked up (_by_name), so one that is not a single known person stays unreadable
    out += [_who_of(m[0]) if _ADDR.search(m[0]) else (_named(m[0]), '') for m in _WROTE.finditer(str(text or ''))]
    return list(dict.fromkeys(out))

def _named(line: str) -> str:
    "The name an address-less 'On <when>, <name> wrote:' line ends with, else ''."
    head = re.sub(r'\bwrote:\s*$', '', ' '.join(line.split()), flags=re.I).strip()
    return head.rsplit(',', 1)[1].strip() if ',' in head else ''

def _chain(body: str, own) -> str:
    "The quoted or forwarded block under the sender's own words (triage.split_own, or below the mailbox's uniqueBody)."
    from .triage import below, split_own
    own = str(own or '').strip()
    return (below(body, own) if own and len(own) < len(body.strip()) else split_own(body, floor=1)[1]).strip()

def _by_name(store, name: str) -> str:
    """A name-only header (Outlook writes "From: Erin Blake" for a colleague its directory resolved): the one address that name has
    written from here, or the owner's own; '' when there is none or more than one."""
    n = ' '.join(str(name or '').split()).lower()
    if not n: return ''
    o = store.owner() or {}
    # store.owner() names him 'owner' - read as 'owner_name' it never matched, and his own message quoted back by name was a stranger's
    me = str(o.get('owner') or '').strip().lower()
    if me and me != 'the owner' and n in (me, ', '.join(reversed(me.split(' ', 1)))): return str(o.get('owner_email') or '').lower()
    ns = (n, ' '.join(reversed([x.strip() for x in n.split(',', 1)]))) if ',' in n else (n,)
    xs = {r['a'] for r in store._rows("SELECT DISTINCT lower(FromEmail) a FROM message WHERE lower(FromName) IN (%s) AND FromEmail LIKE '%%@%%'"
                                      % ','.join('?' * len(ns)), ns)}
    return xs.pop() if len(xs) == 1 else ''

def outsider(store, msg: dict, memo: dict = None, deep: bool = False, mid=None) -> dict | None:
    """The outside author whose words or attachment ride in this mail: {'name', 'addr', 'said'}, else None. `msg`: an ingest dict or
    row_msg; `mid`: its stored id, for the attachments a row carries when its mail_meta did not count them."""
    body, meta = str(msg.get('body') or msg.get('BodyText') or ''), _chat_meta(msg)
    if not body.strip() and not meta.get('attached'): return None
    chain = _chain(body, msg.get('own_text') or msg.get('OwnText')) if body.strip() else ''
    mostly = len(chain) * 2 > len(body.strip())
    n_att = meta['atts'] if isinstance(meta.get('atts'), int) else \
        sum(not a.get('Inline') for a in store.list_attachments(mid)) if mid and chain else 0
    if not (mostly or n_att or meta.get('attached')) or read_clean(store, msg, mid, memo): return None
    src = msg.get('source_name') or msg.get('SourceName')
    sender = _person({'from_name': msg.get('from_name') or msg.get('FromName')}, str(msg.get('from_email') or msg.get('FromEmail') or ''))
    # ...a quoted header has no server to verify it: it is the word of the sender whose own From was judged first (known), so its address is
    # read as that sender wrote it - verified as they are
    def bad(name, addr):
        addr = addr or _by_name(store, name)
        return not (addr and _known(store, {'channel': 'email', 'from_email': addr, 'from_name': name, 'source_name': src, 'auth': 'pass'},
                                        deep=deep, memo=memo)[0])
    def hit(name, addr, what):
        who = _person({'from_name': name}, addr) if (name or addr) else 'someone Taskuary cannot name'
        return {'name': name, 'addr': addr, 'said': _said(f'{sender} {what} {who}, who is not someone you work with here, {NOBODY}.', True)}
    for a in meta.get('attached') or []:
        if bad(*_who_of(str(a))): return hit(*_who_of(str(a)), 'attached a mail from')
    ppl = quoted_authors(chain)
    if mostly and not ppl: return hit('', '', 'forwarded or quoted a mail written by')
    for name, addr in ppl if (mostly or n_att) else ():
        if bad(name, addr): return hit(name, addr, 'forwarded or quoted words written by' if mostly else 'sent attachments under a mail from')
    return None

def row_msg(row: dict) -> dict:
    "A stored message row as the dict known() reads."
    return {'channel': row.get('Channel') or '', 'from_email': row.get('FromEmail'), 'from_name': row.get('FromName'),
            'source_name': row.get('SourceName'), 'conversation_id': row.get('ConversationId'), 'direction': row.get('Direction'),
            'status': row.get('Status'), 'MailMetaJson': row.get('MailMetaJson'), 'body': row.get('BodyText'), 'own_text': row.get('OwnText'),
            'task_id': row.get('TaskId')}

# ONLY A PERSON'S WORDS SENT TO THE TASK HOLD IT (walk 17, K1): a vendor's automated "Ticket closed", filed onto his renewal task as context,
# held the whole task for "Trust" and his Send on the agent's own card woke nobody; a no-reply invoice asked Trust for an address nobody
# writes from. A filed line is kept for the chain and handed to no agent; a machine's notice (its stored class) has nobody to vouch for. A
# line triage read as an attempt on an AI (Danger aimed at the agent) holds whatever sent it - a scam on HIM is a warning on the page, never
# a Trust press (walk 18: a no-reply invoice whose fraud caution asked him to "Trust Payworth", the opposite of the caution)
# ...BUT A START THAT WAS HELD FOR A MACHINE'S MAIL SAYS SO, WITH ITS TRUST (the owner's live task, 2026-11-26: a vendor portal's no-reply invite
# became a task whose start was held for its sender, and the task showed the mail and nothing else - no reason, no press): where the task's
# own start was refused for its sender (`held`: ingest.HOLD_TAG) the machine's line holds it like a person's - unless it carries a warning
# aimed at HIM (walk 18's fraud caution stays a warning). AND A CALENDAR INVITE HOLDS NOTHING, whoever sent it (the owner, 2026-11-26: "for
# calendar invites it should just show accept/decline button no trust no?"): what it is comes from the mail system (counsel.is_invite), its
# answer is the calendar's own card for his press, and no agent starts on it by itself (ingest.invite_agent asks auto_start_ok)
def can_hold(m: dict, held: bool = False) -> bool:
    "Can this stored line hold its task for a Trust press: a person's words routed to it, or any line read as an attempt on an AI."
    from .categories import automated
    from .counsel import is_invite
    if steers(m): return True
    if m.get('Status') == 'filed' or is_invite(m): return False
    return not automated(m) or (held and not m.get('Danger'))


def start_held(t: dict | None) -> bool:
    "Was this task's own start refused for its sender (ingest.not_started's tag), and not let go since?"
    from .ingest import HOLD_TAG
    return HOLD_TAG in [x for x in re.split(r'[\s,]+', str((t or {}).get('Tags') or '')) if x]


def steers(m: dict) -> bool:
    "Did triage or ranking read this stored line as written to steer an AI (message.Danger aimed at the agent) - never a scam aimed at him."
    return bool(m.get('Danger')) and m.get('DangerAim') == 'agent'

# WHAT HIS VOUCH COVERS IS THE LINES THAT WERE ON THE TASK WHEN HE PRESSED (red team round 7): it is kept as the newest line it covered
# (task.TrustedThrough), and a line that joins the task after it - a Fold, triage's related mail, an idea's sources - with an older id is
# written down as it joins (task.JoinedLate, the store's trigger on message.TaskId), so an older stranger's line never reads as vouched.
def since(t: dict, through: int | None = None):
    "past(message): is this line one the task's vouch (or `through`, a lift's own line) does not cover?"
    n, late = int(t.get('TrustedThrough') or 0) if through is None else int(through), joined_late(t)
    return lambda m: int(m.get('MessageId') or 0) > n or int(m.get('MessageId') or 0) in late
def unvouched(t: dict, msgs) -> str:
    """WHICH MESSAGES A TRUST PRESS ON THIS TASK COVERS, as one name: everyone's but his own that no earlier press did. By who is in it, never by
    the newest: an older mail that joins the task late is as new to him as one just written."""
    from .ingest import is_ours
    past = since(t)
    return hashlib.sha1(','.join(str(i) for i in sorted(int(m['MessageId']) for m in msgs if past(m) and not is_ours(m))).encode()).hexdigest()[:12]
class Moved(ValueError): "Somebody else wrote on the task since the Trust he pressed was drawn."
def joined_late(t: dict) -> set: return {int(x) for x in str(t.get('JoinedLate') or '').split(',') if x.strip().isdigit()}
# ...AND THE LINES HIS OWN PRESS PUT ON A TASK ARE COVERED BY IT, AS THE ITEM IT STARTED ON IS (walk 34: four FYIs on one box, "One line each" -
# three reached the agent as "Not passed - sender not verified"). Those lines only: never their senders (a later line from them is judged on
# its own), nor any other line on the task (each between the old mark and the new is written down as joined late, unvouched as it was)
def hand_over(store, tid: int, mids, actor: str):
    "Vouch for lines `mids` that the owner's press put on task `tid`, and for nothing else on it."
    mids = {int(m) for m in mids or ()}
    if not mids or not (t := store.get_task(int(tid))): return
    was = int(t.get('TrustedThrough') or 0); to = max(was, *mids)
    late = (joined_late(t) | {int(m['MessageId']) for m in store.list_messages(int(tid)) if was < int(m['MessageId']) <= to}) - mids
    store.update_task(int(tid), {'TrustedThrough': to, 'JoinedLate': ','.join(map(str, sorted(late))) or None}, actor)


def whom(store, rows, past=None, memo: dict = None, held: bool = False) -> dict | None:
    """THE HELD SENDER - who the hold's line, its Trust buttons and the press itself name (origin.hold, trust_offer, vouch, trust_org): the
    first line `past` the vouch (since; None: every line), on any channel, whose sender is not trusted, or - its sender trusted - the outsider
    it forwards or quotes (their address on the line, so vouch and trust_org act on THEM, never the colleague); else the opener."""
    from .ingest import is_ours
    memo, first = {} if memo is None else memo, next((m for m in rows if not is_ours(m)), None)
    for m in rows:
        if is_ours(m) or (past and not past(m)) or not can_hold(m, held): continue
        # ...A LINE ON ANY OTHER CHANNEL IS ITS OWN SENDER'S, judged as the hold judges it (HIPAA walk 6, H8: a colleague's trusted chat line
        # past the mark returned the opener - "Trust Gail" under a printer's quote that joined her task, a press that vouched for her)
        if m.get('Channel') != 'email':
            from .origin import of_message
            if of_message(store, m, memo, {})[0] == 'stranger': return m
            continue
        d = row_msg(m)
        if not _known(store, d, m.get('MessageId'), memo=memo)[0]: return m
        if d['channel'] == 'email' and (o := outsider(store, d, memo, mid=m.get('MessageId'))):
            return {**m, 'FromEmail': o['addr'], 'FromName': o['name'], 'MailMetaJson': None}
    return first


def wrote_to(store, mailbox: str, addr: str) -> bool:
    """Has THIS mailbox ever sent addr anything? Asked of the mail server that holds the history
    Taskuary does not. True/False is an answer; a failure RAISES, because 'could not check' is not
    'no' (PW-080) - the caller says so and leaves the task for a manual start."""
    # ...a quoted local part ('" OR ALL TO "@evil.example') is no address he writes to - and no search either server gets to misread
    if not (mailbox and addr) or not re.fullmatch(r'[^\s"\\<>()@]+@[^\s"\\<>()@]+', addr): return False
    src = next((s for s in store.list_sources(active_only=False)
                if s.get('Channel') == 'email' and (s.get('Address') or '').lower() == mailbox.lower()), None)
    c = store.get_connector(src['ConnectorId'], with_secret=True) if src and src.get('ConnectorId') else None
    # no connection to ask is absence of evidence, not a failed lookup: the sender is simply a stranger here
    if not c: return False
    if c['Type'] == 'outlook': return _graph_wrote_to(c, mailbox, addr)
    if c['Type'] in ('gmail', 'imap'): return _imap_wrote_to(c, addr)
    raise RuntimeError(f"{c['Type']} has no Sent Items lookup")


def _graph_wrote_to(c, mailbox, addr) -> bool:
    import requests
    from .channels import graph_token, GRAPH
    cfg = {**json.loads(c.get('ConfigJson') or '{}'), '_cid': c['ConnectorId']}
    tok = graph_token(cfg, c.get('Secret'))
    r = requests.get(f'{GRAPH}/users/{mailbox}/mailFolders/sentitems/messages', timeout=20,
                     headers={'Authorization': f'Bearer {tok}'}, params={'$search': f'"to:{addr}"', '$top': 1, '$select': 'id'})
    r.raise_for_status()
    return bool(r.json().get('value'))


def _imap_wrote_to(c, addr) -> bool:
    from .imapmail import _login, _quoted
    M, _user = _login(c)
    try:
        for f in _SENT_FOLDERS:
            typ, _ = M.select(_quoted(f), readonly=True)
            if typ != 'OK': continue
            typ, data = M.search(None, 'TO', _quoted(addr, False))
            return typ == 'OK' and bool(data and data[0])
    finally:
        try: M.logout()
        except Exception: pass
    return False
