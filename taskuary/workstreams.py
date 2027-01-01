"""PROFILES - the owner's hats, one per body of work, as a browser keeps profiles (the owner, 2026-11-26). The code's word for one
is `workstream` (the design 2026-11-01, docs/superpowers/specs/2026-11-01-advisor-understands-the-owner-design.md).

A profile has its accounts (a connection or a mailbox tagged to it - an untagged one serves every profile), its own section of JOB.md
and what was learned under it. A task's agent uses its own profile's accounts and the untagged ones: `may_use` is the one wall, and
every door an agent's call goes through asks it. Nothing else in the app changes with a second profile.

Someone who runs a day job, a side product with a small team and a personal life over the same apps was judged by the day job's norms
everywhere: one flat JOB.md, one title, one company, and nothing that said which hat a mail, a task, an idea or a memory line was under.

A workstream has a name, a one-line `about`, and the signals that place an item in it - the people in it, their domains, the mailboxes
and chat groups it runs on, its repositories. The list is kept in the `workstreams` setting (machine-owned: the bootstrap, the owner's
picker and the Advisor's cards write it); JOB.md carries what a model reads about each - an index and one marked section per
workstream (`<!-- ws:<slug>:start -->` ... `<!-- ws:<slug>:end -->`), the owner's own lines outside the markers surviving as always.
One workstream may be PERSONAL: it is never learned from and never raised (the owner, 2026-11-01: personal asks are FYI).

Placing an item reads the strongest signal first: the account it came in on when that is tagged (plain code, before any model), the
thread it is on, then the mailbox or chat group (only one that serves a single
workstream decides), the repository, the people on it, their domain - and else triage's model, which has the list and names the best
fit - nothing only when two fit equally or none does (the owner, 2026-11-09)."""
import json, re
from collections import Counter

from .readonce import kept

KEY = 'workstreams'
SIGNALS = ('people', 'domains', 'mailboxes', 'channels', 'repos')
INDEX_START, INDEX_END = '<!-- workstreams:start -->', '<!-- workstreams:end -->'
def start(slug): return f'<!-- ws:{slug}:start -->'
def end(slug): return f'<!-- ws:{slug}:end -->'
def slugify(name: str) -> str: return re.sub(r'[^a-z0-9]+', '-', str(name or '').lower()).strip('-')[:40] or 'work'
def _low(xs): return [str(x).strip().lower() for x in xs or () if str(x).strip()]


def _norm(w: dict) -> dict:
    name = ' '.join(str(w.get('name') or '').split()) or 'Work'
    out = {'slug': w.get('slug') or slugify(name), 'name': name, 'about': ' '.join(str(w.get('about') or '').split())[:240],
           'personal': bool(w.get('personal')), 'status': w.get('status') or 'active'}
    return out | {k: list(dict.fromkeys(_low(w.get(k)))) for k in SIGNALS}


def streams(store, every: bool = False) -> list:
    """The owner's workstreams, as kept - active and quiet ones; `every` adds the proposed ones the owner has not confirmed."""
    xs = [dict(x) for x in kept(('streams', id(store)), lambda: _kept_streams(store))]
    return xs if every else [x for x in xs if x['status'] != 'proposed']


def _kept_streams(store) -> list:
    try: xs = json.loads(store.get_setting(KEY) or '[]') or []
    except ValueError: xs = []
    return [_norm(x) for x in xs if isinstance(x, dict)]


def get(store, slug: str) -> dict | None: return next((w for w in streams(store, True) if w['slug'] == slug), None)
def names(store) -> dict: return {w['slug']: w['name'] for w in streams(store, True)}
def personal(store) -> set: return {w['slug'] for w in streams(store, True) if w['personal']}


def save(store, xs: list, actor: str = 'workstreams'):
    xs = [_norm(x) for x in xs]
    seen, out = set(), []
    for w in xs:                                   # one slug, one workstream
        if w['slug'] in seen: continue
        seen.add(w['slug']); out.append(w)
    store.set_setting(KEY, json.dumps(out), actor)
    write_job(store, actor)
    return out


def upsert(store, w: dict, actor: str = 'workstreams') -> dict:
    """Add a workstream, or merge signals into the one with its slug (the owner's name and about win over a machine's)."""
    w = _norm(w)
    xs, hit = streams(store, True), None
    for x in xs:
        if x['slug'] == w['slug']:
            hit = x
            for k in SIGNALS: x[k] = list(dict.fromkeys(x[k] + w[k]))
            if w['about'] and not x['about']: x['about'] = w['about']
            if w['status'] == 'active': x['status'] = 'active'
            x['personal'] = x['personal'] or w['personal']
    if not hit: xs.append(w)
    save(store, xs, actor)
    return get(store, w['slug'])


STAMPED = ('task', 'message', 'idea', 'learned_line', 'memory_line', 'connector', 'source')      # every table that says which profile a row is under

def remove(store, slug: str, actor: str = 'owner'):
    """The profile goes, and so does its name on everything that carried it: a line learned under a removed one was hidden from every
    placed task for good (memory._bears), and its accounts stayed walled to a profile nobody could move a task to."""
    save(store, [w for w in streams(store, True) if w['slug'] != slug], actor)
    for t in STAMPED: store._exec(f"UPDATE {t} SET Workstream='' WHERE Workstream=?", (slug,))


# ── A PROFILE'S ACCOUNTS, AND THE ONE WALL (the owner, 2026-11-26) ────────────────────────────────────────────────────────────────────
def of_account(store, account, channel: str = 'email') -> str:
    """The profile an account is tagged to - '' when it serves every profile. `account` is a connection (its id or row) or the address
    a mailbox or chat is read by on `channel`: that source's own tag, else its card's. A tag counts only while two profiles are kept:
    with one, every account is that one's and the app is as it was."""
    return tagger(store)(account, channel)


def tagger(store):
    """of_account for many accounts: the profiles, the sources and the cards read once, however many accounts are asked (a page's read
    asks the wall of every mailbox on every card it draws)."""
    return kept(('tagger', id(store)), lambda: _tagger(store))


def _tagger(store):
    live = {w['slug'] for w in streams(store)}
    if len(live) < 2: return lambda account, channel='email': ''
    got = {}
    def srcs():
        if 'srcs' not in got: got['srcs'] = store.list_sources(False)
        return got['srcs']
    def card(cid):
        if ('card', cid) not in got: got['card', cid] = store.get_connector(cid)
        return got['card', cid]
    def tag(account, channel: str = 'email') -> str:
        if account in (None, ''): return ''
        if isinstance(account, dict): account = account.get('ConnectorId') or account.get('connector_id')
        own, cid = '', int(account) if isinstance(account, int) or str(account).isdigit() else None
        if cid is None:
            a = str(account).strip().lower()
            rows = [s for s in srcs() if str(s.get('Address') or '').strip().lower() == a]
            if (s := next((s for s in rows if str(s.get('Channel') or '').lower() == str(channel or '').lower()), rows[0] if rows else None)):
                own, cid = s.get('Workstream') or '', s.get('ConnectorId')
            else:                                               # a mail card's own address, read with no source row (outbound.mailboxes)
                from .channels import _cfg
                cid = next((c['ConnectorId'] for c in store.list_connectors()
                            if a and a in _low([(k := _cfg(c)).get('address'), k.get('account')])), None)
        t = own if own in live else (card(cid) or {}).get('Workstream') or '' if cid else ''
        return t if t in live else ''
    return tag


def tag_account(store, slug: str, connector_id: int = None, source_id: int = None, actor: str = 'owner') -> dict:
    """The owner's pick on a connection card: this account is one profile's, or ('') every profile's. One row, one tag - an account in
    two profiles cannot be stored."""
    slug = slug or ''
    if slug and not get(store, slug): raise ValueError(f'no profile {slug}')
    t, col, n = ('source', 'SourceId', source_id) if source_id else ('connector', 'ConnectorId', connector_id)
    if not n or not store._one(f'SELECT 1 AS x FROM {t} WHERE {col}=?', (int(n),)): raise ValueError('no such account')
    store._exec(f'UPDATE {t} SET Workstream=? WHERE {col}=?', (slug, int(n)))
    store.audit(t, int(n), 'set_workstream', actor, detail={'to': slug})
    return {'workstream': slug}


def own_first(store, tid, cards) -> list:
    "`cards` with those of task `tid`'s own profile first (the owner, 2026-12-28: \"first use the one from same profile of course\"), else as they stand."
    if not tid or not (mine := of_task(store, int(tid))): return list(cards)
    tag = tagger(store)
    return sorted(cards, key=lambda c: tag(c['ConnectorId']) != mine)


def may_use(store, tid, account, channel: str = 'email') -> bool:
    """THE ONE WALL: may the agent on task `tid` use this account - it is untagged, or tagged to the task's own profile. Asked by every
    door an AGENT's call goes through (a connector call, a send-from mailbox, a mail read, the calendar); the owner's own presses are
    his and are never asked - nor is the Assistant on the rail, which is his across every profile."""
    return wall(store, tid)(account, channel)


def wall(store, tid):
    "may_use for many accounts of one task: its profile and the accounts' tags read once (tagger)."
    if not tid: return lambda account, channel='email': True
    tag, mine = tagger(store), {}
    def ok(account, channel: str = 'email') -> bool:
        if not (t := tag(account, channel)): return True
        if 'ws' not in mine: mine['ws'] = of_task(store, int(tid))
        if t == mine['ws']: return True
        from .general import is_dock
        if 'dock' not in mine: mine['dock'] = is_dock(store.get_task(int(tid)))
        return mine['dock']
    return ok


def sees(store, tid, other) -> bool:
    """May the agent on task `tid` be shown task `other` where it searches across tasks (a search, a person's other tasks, what earlier
    tasks settled): one under its own profile, or under none - another profile's work is made of that profile's accounts (may_use)."""
    if not tid or not shown(store): return True
    ws = of_task(store, int(other))
    if not ws or ws == of_task(store, int(tid)): return True
    from .general import is_dock
    return is_dock(store.get_task(int(tid)))


def move_card(store, tid, account, then: str = '', channel: str = 'email') -> dict | None:
    """An agent's call on an account its task may not use is never run and never a flat no: ONE card on the task, "Move this task to
    <profile>" - his press is the move the task's own picker makes, and the call is the card's `then`. None when the task may use the
    account; else {review, says} - the facts the call is answered with."""
    if may_use(store, tid, account, channel): return None
    slug = of_account(store, account, channel)
    name, mine = names(store)[slug], names(store).get(of_task(store, int(tid)))
    c = store.get_connector(int(account)) if isinstance(account, int) or str(account).isdigit() else None
    what = (c or {}).get('Name') or (c or {}).get('Type') or str(account.get('Name') if isinstance(account, dict) else account)
    fact = f"{what} is an account of the profile {name}, and this task is " + (f"under {mine}" if mine else 'under no profile') + ': nothing was run'
    from . import proposals
    from .selfclose import CARD_TAIL
    q = proposals.queue(store, int(tid), {'action': 'move_profile', 'profile': slug, 'name': name, 'why': f"it needs {what}"[:200],
                                          **({'then': then} if then else {})}, 'taskuary', refused=(miss := []))
    if not q: return {'review': None, 'says': f"{fact} - {miss[0] if miss else 'the move was not put to him'}."}
    return {'review': q['reviewId'], 'says': f"{fact}. Moving this task to {name}: {CARD_TAIL}"}


# A LETTER FROM HIS OTHER PROFILE'S MAILBOX IS ITS OWN CARD (the card-tool design, 2026-11-27, the owner's written OK to change locked rules 1
# and 2): it was a move card, a wake, a new proposal and then Send. The letter carries the From the agent asked for and the profile it moves
# its task to (`move` on its envelope); his one press moves the task (set_task, as the picker) and sends - nothing goes before it
def move_to(store, tid, account, channel: str = 'email') -> str:
    "The profile a letter from `account` moves task `tid` to at his press - '' where the task may use it as it stands."
    return '' if may_use(store, tid, account, channel) else of_account(store, account, channel)


def press_moves(store, rv: dict) -> dict | None:
    "{from, to}: the profiles his press on letter `rv` moves its task between, by name, as its card says it - None where it moves nothing."
    try: to = (json.loads((rv or {}).get('Deliver') or '{}') or {}).get('move')
    except (TypeError, ValueError, AttributeError): to = None
    if not to or not (rv or {}).get('TaskId') or (was := of_task(store, int(rv['TaskId']))) == to: return None
    ns = names(store)
    return {'from': ns.get(was) or 'no profile', 'to': ns.get(to, to)}


def moved_by(store, rv: dict, actor: str) -> str:
    "His press on letter `rv` moves its task where its card says, before it sends: the profile it was under ('' for none), or None for no move."
    if not press_moves(store, rv): return None
    was = of_task(store, int(rv['TaskId']))
    set_task(store, int(rv['TaskId']), json.loads(rv['Deliver'])['move'], actor)
    return was


def knows(store, tid, address) -> bool:
    """May the agent on task `tid` be shown what is kept about this person where it reads across people (the memory's lookup): someone all of
    whose mail is in accounts of another profile is that profile's - the one wall (may_use), asked of where their mail is. Anyone with mail
    in an account the task may use, or with none kept, is shown."""
    a = str(address or '').strip().lower()
    if not tid or '@' not in a or not shown(store): return True
    at = store._rows("SELECT DISTINCT IFNULL(SourceName,'') AS s, IFNULL(Channel,'email') AS c FROM message "
                     "WHERE lower(IFNULL(FromEmail,''))=? OR lower(IFNULL(RecipientsJson,'')) LIKE ?", (a, f'%{a}%'))
    return not at or any(may_use(store, tid, r['s'], r['c']) for r in at)


# THE WALL NEVER HIDES THAT THE OTHER SIDE EXISTS (walk 26, 2026-11-27: told only its own profile's accounts, an agent asked him to connect a
# mailbox that was connected, under his other profile): what is connected under each other profile, by name alone, and what a call on one
# comes to (move_card) - facts beside the list of what the task may use. Nothing of what those accounts hold
def elsewhere(store, tid) -> str:
    "The accounts connected under his other profiles, by name, as the agent on task `tid` is told of them - '' with one profile, or no wall."
    if not tid or not shown(store): return ''
    from .general import is_dock
    from .outbound import mailboxes
    if is_dock(store.get_task(int(tid))): return ''
    mine, by = of_task(store, int(tid)), {}
    boxes = [m['address'] for m in mailboxes(store)]
    for w in shown(store):
        if w['slug'] == mine: continue
        got = [b for b in boxes if of_account(store, b) == w['slug']]
        got += [x for x in accounts(store, w['slug']) if x.lower() not in {g.lower() for g in got}]
        if got: by[w['name']] = got
    if not by: return ''
    here = f"under {names(store)[mine]}" if mine in names(store) else 'under no profile'
    return (f"CONNECTED UNDER HIS OTHER PROFILES (this task is {here}; a letter from one of these mailboxes is its own card, whose press moves this "
            f"task there; any other call on one runs nothing and raises the card that moves it): " + '; '.join(f"{n} - {', '.join(xs)}" for n, xs in by.items()))


def own_mailbox(store, tid) -> str | None:
    "The first mailbox tagged to the task's own profile - where its mail leaves from when it came in on none it may use."
    from .outbound import mailboxes
    ws = of_task(store, int(tid)) if tid else ''
    return next((m['address'] for m in mailboxes(store) if ws and of_account(store, m['address']) == ws), None)


# ── PLACING AN ITEM ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _addresses(m: dict) -> list:
    """The people on a message other than the owner's own mailbox: who wrote it, or who it went to when the owner wrote it."""
    if (m.get('Direction') or 'in') == 'out':
        try: rs = json.loads(m.get('RecipientsJson') or '[]') or []
        except ValueError: rs = []
        return _low((r.get('email') if isinstance(r, dict) else r) for r in rs)
    return _low([m.get('FromEmail')])


def _one(hits: list) -> str:
    """The workstream most signals name, when exactly one leads; '' on a tie or nothing."""
    c = Counter(h for h in hits if h).most_common(2)
    return c[0][0] if c and (len(c) == 1 or c[0][1] > c[1][1]) else ''


def by_signals(xs: list, m: dict) -> tuple:
    """(slug, why) from the message's own signals, strongest first; ('', '') when none decides."""
    src, ch = str(m.get('SourceName') or '').strip().lower(), str(m.get('Channel') or '').strip().lower()
    def only(k, v):
        ws = [w['slug'] for w in xs if v and v in w[k]]
        return ws[0] if len(ws) == 1 else ''
    conv = str(m.get('ConversationId') or '').strip().lower()
    for k, v, why in (('channels', conv, 'chat'), ('channels', f'{ch}:{src}', 'chat group'), ('mailboxes', src, 'mailbox'), ('repos', src, 'repository')):
        if (s := only(k, v)): return s, why
    people = _addresses(m)
    if (s := _one([w['slug'] for a in people for w in xs if a in w['people']])): return s, 'people'
    if (s := _one([w['slug'] for a in people for w in xs if a.split('@')[-1] in w['domains']])): return s, 'domain'
    return '', ''


def of_message(store, m: dict) -> str:
    """The workstream of one message: its own if stamped, else the tagged account it came in on, else the thread's, else its signals.
    '' when nothing decides."""
    if m.get('Workstream'): return m['Workstream']
    xs = streams(store)
    if not xs: return ''
    # THE ACCOUNT DECIDES (the owner, 2026-11-26): mail into a mailbox tagged to a profile is that profile's, on a thread another started too
    if (s := of_account(store, m.get('SourceName'), m.get('Channel') or 'email')): return s
    if m.get('ConversationId'):
        r = store._one("SELECT Workstream FROM message WHERE ConversationId=? AND IFNULL(Workstream,'')<>'' ORDER BY MessageId DESC LIMIT 1",
                       (m['ConversationId'],))
        if r and r['Workstream'] in {w['slug'] for w in xs}: return r['Workstream']
    return by_signals(xs, m)[0]


def stamp_message(store, mid: int, slug: str = None) -> str:
    """Write the message's workstream (the given one - triage's or the owner's - else its signals). Returns it."""
    m = store.get_message(mid)
    if not m: return ''
    s = slug if slug is not None else of_message(store, {**m, 'Workstream': ''})
    if s and s != (m.get('Workstream') or ''): store._exec('UPDATE message SET Workstream=? WHERE MessageId=?', (s, mid))
    return s


def of_task(store, tid: int) -> str:
    """The task's workstream: its own once set (the owner's pick always), else what its messages say - read, never written: settle writes it."""
    return kept(('of_task', id(store), tid), lambda: _of_task(store, tid))


def _of_task(store, tid: int) -> str:
    t = store.get_task(tid)
    if not t: return ''
    if t.get('Workstream'): return t['Workstream']
    return of_rows(store, store._rows('SELECT * FROM message WHERE TaskId=? ORDER BY MessageId', (tid,)))
def of_rows(store, msgs) -> str:
    "The workstream a task's messages say, its first that says one deciding - written with its origin by the write that brought them (origin.judge)."
    if not streams(store): return ''
    return next((s for m in sorted(msgs, key=lambda m: m['MessageId']) if (s := of_message(store, m))), '')


def set_task(store, tid: int, slug: str, actor: str = 'owner') -> dict:
    """The owner moves a task to a workstream (the task's picker, or Wrong here): the task, its messages and its ideas follow, and the
    people on it are placed there from now on - the correction teaches the map, never a rule about words."""
    t = store.get_task(tid)
    if not t: raise ValueError(f'no task {tid}')
    slug = slug or ''
    if slug and not get(store, slug): raise ValueError(f'no workstream {slug}')
    was = t.get('Workstream') or ''
    store._exec('UPDATE task SET Workstream=? WHERE TaskId=?', (slug, tid))
    store._exec('UPDATE message SET Workstream=? WHERE TaskId=?', (slug, tid))
    store._exec("UPDATE idea SET Workstream=? WHERE json_extract(ActionJson,'$.tid')=?", (slug, tid))
    if slug and actor == 'owner':
        people = {a for m in store._rows('SELECT * FROM message WHERE TaskId=?', (tid,)) for a in _addresses(m)} - _owner_addresses(store)
        xs = streams(store, True)
        for w in xs:
            if w['slug'] == slug: w['people'] = list(dict.fromkeys(w['people'] + sorted(people)))
            elif w['slug'] == was: w['people'] = [p for p in w['people'] if p not in people]
        save(store, xs, actor)
    store.audit('task', tid, 'set_workstream', actor, detail={'from': was, 'to': slug})
    if hasattr(store, '_poke'): store._poke('task-changed', task_id=tid)
    return {'taskId': tid, 'workstream': slug, 'was': was}


def _owner_addresses(store) -> set:
    from .ingest import own_addresses, owner_addresses
    return set(_low(own_addresses(store) | owner_addresses(store)))


# ── PERSONAL IS NEVER LEARNED FROM (the owner, 2026-10-23 and 2026-11-01: personal asks are FYI, never learned from) ─────────────────────
def is_personal(store, tid=None, mid=None, src: str = None, m: dict = None) -> bool:
    """Whether a task, a message, or an evidence id (msg12, task7, idea3, rv4, sv9, out5, fs7) is under a personal workstream."""
    ps = personal(store)
    if not ps: return False
    if src:
        hit = re.match(r'^([a-z]+)(\d+)$', str(src))
        k, n = (hit.group(1), int(hit.group(2))) if hit else ('', None)
        if k in ('msg', 'sv') and n: mid = n
        elif k in ('task', 'fs') and n: tid = n
        elif k == 'idea' and n:
            i = store._one('SELECT Workstream, ActionJson FROM idea WHERE IdeaId=?', (n,)) or {}
            if i.get('Workstream') in ps: return True
            try: a = json.loads(i.get('ActionJson') or '{}') or {}
            except ValueError: a = {}
            tid, mid = a.get('tid'), a.get('mid')
        elif k == 'rv' and n:
            r = store._one('SELECT TaskId, MessageId FROM review WHERE ReviewId=?', (n,)) or {}
            tid, mid = r.get('TaskId'), r.get('MessageId')
        elif k == 'say' and n: tid = (store._one('SELECT TaskId FROM comment WHERE CommentId=?', (n,)) or {}).get('TaskId')
        elif k == 'out' and n:
            r = store._one('SELECT TargetKind, TargetId FROM outcome WHERE Id=?', (n,)) or {}
            if r.get('TargetKind') == 'task': tid = r.get('TargetId')
    if m is None and mid:
        try: m = store.get_message(int(mid))
        except (TypeError, ValueError): m = None
    if m:
        if of_message(store, m) in ps: return True
        if not tid and m.get('TaskId'): tid = m['TaskId']
    if tid:
        try: return of_task(store, int(tid)) in ps
        except (TypeError, ValueError): return False
    return False


def of_evidence(store, ids) -> str:
    """The workstream a learned line was learned under: the one most of its evidence (msg12, task7, rv4, ...) is placed in, when one
    leads; '' when the evidence is spread across hats or unplaced - such a line is everyone's."""
    if not streams(store): return ''
    hits = []
    for e in ids or ():
        m = re.match(r'^([a-z]+)(\d+)$', str(e).strip())
        if not m: continue
        k, n = m.group(1), int(m.group(2))
        try:
            if k in ('msg', 'sv'): hits.append(of_message(store, store.get_message(n) or {}))
            elif k in ('task', 'fs'): hits.append(of_task(store, n))
            elif k == 'rv': hits.append(of_task(store, (store._one('SELECT TaskId FROM review WHERE ReviewId=?', (n,)) or {}).get('TaskId') or 0))
            elif k == 'idea': hits.append((store._one('SELECT Workstream FROM idea WHERE IdeaId=?', (n,)) or {}).get('Workstream') or '')
            elif k == 'out':
                r = store._one('SELECT TargetKind, TargetId FROM outcome WHERE Id=?', (n,)) or {}
                if r.get('TargetKind') == 'task': hits.append(of_task(store, r['TargetId']))
        except Exception: continue
    return _one(hits)


def shown(store) -> list:
    """The profiles a screen names - on a task, a rail row, a connection card's picker: all of them once there are two, none while
    there is one (the owner, 2026-11-26: with one profile the app looks exactly as it did)."""
    xs = streams(store)
    return xs if len(xs) > 1 else []


def memories(store, slug: str) -> list:
    "What was learned under one profile, as its lines read - About you lists them beside its section of JOB.md."
    from . import memory
    return [r['Text'] for r in memory.rows(store) if r.get('Workstream') == slug]


def accounts(store, slug: str) -> list:
    "The accounts tagged to one profile, by name: its connections, and the mailboxes tagged apart from their card."
    return ([c.get('Name') or c['Type'] for c in store.list_connectors() if c.get('Workstream') == slug]
            + [s['Address'] for s in store.list_sources(False) if s.get('Workstream') == slug and s.get('Address')])


def label(store, slug: str) -> dict | None:
    """What a screen shows beside an item: {slug, name, personal} - None when it has no workstream, or there is only the one."""
    w = next((w for w in shown(store) if w['slug'] == slug), None) if slug else None
    return {'slug': w['slug'], 'name': w['name'], 'personal': w['personal']} if w else None


# ── JOB.md: AN INDEX AND ONE SECTION PER WORKSTREAM ───────────────────────────────────────────────────────────────────────────────────
def index_text(xs: list) -> str:
    rows = [f"- **{w['name']}**" + (f" - {w['about']}" if w['about'] else '') + (' (personal: never learned from)' if w['personal'] else '')
            + (' (quiet)' if w['status'] == 'quiet' else '') for w in xs]
    return '## My workstreams\n' + ('\n'.join(rows) if rows else '- (none yet)')


def splice(doc: str, a: str, b: str, body: str, append: bool = True) -> str:
    """`doc` with the block between markers a..b replaced by body (markers kept); appended at the end when absent and `append`."""
    block = f'{a}\n{body.strip()}\n{b}'
    if a in doc and b in doc:
        head, rest = doc.split(a, 1)
        return head + block + rest.split(b, 1)[1]
    return (doc.rstrip() + '\n\n' + block + '\n') if append else doc


def section(store, slug: str) -> str:
    """The workstream's own section of JOB.md as written (comments stripped), '' when it has none."""
    doc = store.doc('job') or ''
    if start(slug) not in doc or end(slug) not in doc: return ''
    return re.sub(r'<!--.*?-->', '', doc.split(start(slug), 1)[1].split(end(slug), 1)[0], flags=re.S).strip()


def write_section(store, slug: str, body: str, actor: str = 'workstreams'):
    """Replace one workstream's section (the bootstrap and the weekly refresh write here; the owner edits it in Docs)."""
    w = get(store, slug)
    if not w: raise ValueError(f'no workstream {slug}')
    body = body.strip()
    if not body.startswith('### '): body = f"### {w['name']}\n{body}"
    store.save_doc('job', splice(store.get_doc('job') or '', start(slug), end(slug), body), actor)


def write_job(store, actor: str = 'workstreams'):
    """The index block, and a section skeleton for every non-personal workstream that has none (never overwriting a written one)."""
    xs = streams(store)
    doc = store.get_doc('job') or ''
    new = splice(doc, INDEX_START, INDEX_END, index_text(xs))
    for w in xs:
        if w['personal'] or start(w['slug']) in new: continue
        new = splice(new, start(w['slug']), end(w['slug']), f"### {w['name']}\n" + (f"- {w['about']}" if w['about'] else '- (what this work is, and my role in it)'))
    if new != doc: store.save_doc('job', new, actor)


# ── WHAT EACH READER GETS (the design's S4: readers get the item's workstream, not the first 600 characters of everything) ─────────────
_SECTION = re.compile(r'<!-- ws:([a-z0-9-]+):start -->(.*?)<!-- ws:\1:end -->', re.S)


def _clean(t: str) -> str: return re.sub(r'\n{3,}', '\n\n', re.sub(r'<!--.*?-->', '', t, flags=re.S)).strip()


def job_view(store, keep: str = None) -> str:
    """JOB.md as an item under workstream `keep` reads it: the index, the owner's own lines, and that workstream's section - the other
    workstreams' sections left out, since a day-job colleague's norms are noise on a side product's task. `keep` None: all of it."""
    doc = store.doc('job') or ''
    if keep is not None: doc = _SECTION.sub(lambda m: m.group(0) if m.group(1) == keep else '', doc)
    return _clean(doc)


def job_brief(store, per: int = 600, limit: int = None) -> str:
    """JOB.md for a reader that serves every workstream (triage, the memory's reflection): the index and each section, cut to `per`
    characters, FIRST - so a cut at `limit` never drops a second workstream - and then the rest of the document."""
    doc = store.doc('job') or ''
    secs = [(m.group(1), _clean(m.group(2))) for m in _SECTION.finditer(doc)]
    idx = _clean(doc.split(INDEX_START, 1)[1].split(INDEX_END, 1)[0]) if INDEX_START in doc and INDEX_END in doc else ''
    rest = _SECTION.sub('', doc)
    if INDEX_START in rest and INDEX_END in rest: rest = rest.split(INDEX_START, 1)[0] + rest.split(INDEX_END, 1)[1]
    head = '\n\n'.join([idx] + [s[:per] for _, s in secs if s]) if (idx or secs) else ''
    out = '\n\n'.join(x for x in (head, _clean(rest)) if x)
    return out[:limit] if limit else out


def menu(store) -> str:
    """The workstreams as triage is shown them: one line each, its slug first - the model names one, or null."""
    return '\n'.join(f"- {w['slug']}: {w['name']}" + (f" - {w['about']}" if w['about'] else '') + (' (personal)' if w['personal'] else '')
                     for w in streams(store))


def from_menu(answer, shown: str) -> str:
    """A slug triage answered, only if it was one it was shown."""
    s = str(answer or '').strip().lower()
    return s if s and re.search(rf'^- {re.escape(s)}: ', shown or '', re.M) else ''
