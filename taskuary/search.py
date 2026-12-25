"""ONE SEARCH OVER EVERYTHING (the owner, 2026-10-13: "i want to be able to search for anything so search would bring up
tasks/emails/chats/pr etc etc with little pill on it"). The rail's box found tasks by their words and the filter found
a source by its name; a mail no task holds - filed, fyi, a thread between other people - was findable from nowhere.

Three readers, one answer: tasks by their own words (store.list_tasks, the same match the Tasks tab makes), every
arrived message by the full-text index (store.message_search: subject, sender and body, best match first), and the
connected sources by name. Each hit says what it IS (`type`, the pill) and how to open it - a task by its id, a message
by its own id (with the task holding it, when one does), a source as the rail's filter.

...and THE APP'S OWN PLACES (the 2026-10-19 UI walk, G9): "Gmail" and "model" found nothing, though a Connections card and four
settings are called that. The setting schema and the connector catalogue are the registry - the same files those pages draw
from - and a hit carries the link (`href`) that opens the page at it, the road every in-app link takes (appLinks.js).

Each answer says how much there was (`totals` by type, past the caps; `capped` when the mail index stopped counting) - the
footer said "15 of 15" over a list cut at eight tasks - and a hit says WHY it matched (`why`) when nothing it shows does:
"Ruth Bennett" listed six tasks with no Ruth anywhere on them."""
import json, re
from datetime import datetime, timedelta
from urllib.parse import quote
from . import connectorcatalog, settings_schema, wanames
from .store import _fold, SQLiteStore, task_ref, TQ_REF, TYPED_REF
from .inboxes import TYPES as INBOXES

from .routing import CHAT_CHANNELS as CHAT        # the one list of chat channels (routing.py)
TICKET = {'jira', 'asana', 'monday', 'linear', 'clickup', 'todoist', 'trello', 'notion', 'azdo', 'sentry', 'pagerduty', *INBOXES}
CLOSED = ('done', 'dropped')
N_TASKS, N_MSGS, N_SRCS, N_PLACES = 8, 30, 6, 6


def kind_of(m: dict) -> str:
    """The pill a message wears: what the owner would call it, not the connector it came through."""
    ch, link = m.get('Channel') or '', m.get('SourceLink') or ''
    if ch in ('github', 'gitlab'): return 'pr' if '/pull/' in link or '/merge_requests/' in link else 'issue'
    if ch == 'email': return 'email'
    if ch in CHAT: return 'chat'
    if ch == 'assistant': return 'advisor'
    if ch == 'report': return 'report'
    if ch == 'own': return 'note'
    return 'ticket' if ch in TICKET else 'item'


def _first_line(t: str) -> str: return next((l.strip() for l in str(t or '').splitlines() if l.strip()), '')


def _title(m: dict) -> str:
    s = (m.get('Subject') or '').strip()
    # a code host's subject leads with "owner/repo#123 " - the repository is the subtitle's to say; the number stays
    if m.get('Channel') in ('github', 'gitlab'): s = re.sub(r'^\S+/\S+(#\d+)\s+', r'\1 ', s)
    return s or (m.get('TriageTitle') or '').strip() or _first_line(m.get('OwnText') or m.get('BodyText'))[:140] or '(no subject)'


def snippet(text: str, words, width: int = 150) -> str:
    """The passage around the first word that matched, on one line - or the start, when none is in the body."""
    # ...a report carries its rows under its words as JSON (reports.py), which is nothing to read: the passage is from the words
    t = re.sub(r'\s+', ' ', re.sub(r'\{"[^{}]*\}', ' ', str(text or ''))).strip()
    if not t: return ''
    low = t.lower()
    at = min((i for i in (low.find(w.lower()) for w in words) if i >= 0), default=-1)
    if at < 0: return t[:width] + ('…' if len(t) > width else '')
    lo = max(0, at - width // 3)
    lo = t.rfind(' ', 0, lo) + 1 if lo else 0       # start on a word, not inside one
    return ('…' if lo else '') + t[lo:lo + width].strip() + ('…' if lo + width < len(t) else '')


def _where(m: dict, store=None) -> str:
    ch = m.get('Channel') or ''
    if ch == 'whatsapp' and store is not None:
        jid = str(m.get('ConversationId') or '').removeprefix('whatsapp:')
        if wanames.is_jid(jid):
            return wanames.name_of(store, jid) or (m.get('SourceName') if wanames.is_group(jid) else '') or wanames.label(jid)
    if ch == 'email':
        try: to = ', '.join((json.loads(m.get('RecipientsJson') or '{}') or {}).get('to') or [])
        except (ValueError, AttributeError): to = ''
        return f'to {to[:60]}' if to else m.get('SourceName') or ''
    return m.get('SourceName') or ch


def _in(text, w) -> bool:
    "The store's own match: a LIKE %word%, folded - or what the word is short for (SQLiteStore.SHORT_FOR)."
    t, w = _fold(text), _fold(w)
    return w in t or SQLiteStore.SHORT_FOR.get(w, w) in t


def _ids(words) -> set:
    """The task ids typed outright - TQ-0004, tq-4, or a bare 4 - which put that task first: "4" listed TQ-0004 fourth."""
    return {int(m[1]) for w in words if (m := TYPED_REF.fullmatch(w))}


def named(q) -> set:
    """The tasks `q` names by their own ref - TQ-1518 anywhere in it, or a number that is all of it (#1518): each is found whatever else was
    typed (the walk, 2026-12-10: 'TQ-1518' was answered "nothing has every word", then unrelated mail)."""
    q = str(q or '')
    return {int(n) for n in TQ_REF.findall(q)} | _ids([q.strip(' #.,;:')])


def _holder(a: str) -> str:
    """An assignee as the owner reads it: the address or the agent, not the store's 'person:' / 'agent:' key (verify, 2026-10-20)."""
    kind, _, who = str(a or '').partition(':')
    return f'the {who} agent' if kind == 'agent' and who else who if kind == 'person' and who else str(a or '')


def _clip(s, n: int = 70) -> str: s = str(s or ''); return s if len(s) <= n else s[:n - 1] + '…'


def _task_why(t: dict, words, mail: list) -> str:
    """Where the words matched that the row does not show: the title, summary, kind, source and ref are on it already.
    ...and WHAT it matched, every time: "a link on its mail" named no link - the mail's id and link are said as they are."""
    seen = ' '.join(str(t.get(k) or '') for k in ('Title', 'Summary', 'Kind', 'Source')) + f" {task_ref(t['TaskId'])} {t['TaskId']}"
    def on_mail(k, say): return next((say(m[k]) for m in mail if _in(m.get(k), w)), '')
    out = []
    for w in (w for w in words if not _in(seen, w)):
        said = (f"tagged {t['Tags']}" if _in(t.get('Tags'), w) else f"assigned to {_holder(t['Assignee'])}" if _in(t.get('Assignee'), w) else
                next((f"a mail on it is from {m.get('FromName') or m.get('FromEmail')}" for m in mail
                      if _in(m.get('FromName'), w) or _in(m.get('FromEmail'), w)), '') or
                on_mail('Subject', lambda v: f"a mail on it: {_clip(v)}") or
                next((f"it came in on {m.get('SourceName') or m.get('Channel')}" for m in mail
                      if _in(m.get('SourceName'), w) or _in(m.get('Channel'), w)), '') or
                (f"its source reference {_clip(t['SourceRef'])}" if _in(t.get('SourceRef'), w) else '') or
                on_mail('SourceLink', lambda v: f"a mail on it links to {_clip(re.sub(r'^https?://(www[.])?', '', v))}") or
                on_mail('ExternalId', lambda v: f"the id of a mail on it: {_clip(v)}") or 'a mail on it')
        if said not in out: out.append(said)
    return '; '.join(out)


# THE FILTER WORDS (the owner, 2026-12-25: "if you search for today, it should say today or open or closed or like email"): `is:open`,
# `from:erin`, `in:teams`, `when:today`, typed among the words or picked from what the box suggests (searchWords.js). They are a command's
# grammar, never a meaning read into plain words: "today" typed alone is still a word to find. Two of one key are either, two keys are both.
# A key with nothing after it yet, or a value it does not have, is left out. `status:` and `done:today` came first and still answer
DONE_TODAY, N_KIND = 'done:today', 40            # ...a kind asked for by name shows more of itself than the mixed list has room for
_TOKEN = re.compile(r'(?<!\S)(is|in|from|when|status|done):(?:"([^"]*)"?|(\S*))', re.I)
_CODE, _PULL = "m.Channel IN ('github','gitlab')", "(IFNULL(m.SourceLink,'') LIKE '%/pull/%' OR IFNULL(m.SourceLink,'') LIKE '%/merge_requests/%')"
_in_list = lambda col, vs: f"{col} IN ({','.join(repr(v) for v in sorted(vs))})"
MSG_KINDS = {'email': "m.Channel='email'", 'chat': _in_list('m.Channel', CHAT), 'pr': f'{_CODE} AND {_PULL}', 'issue': f'{_CODE} AND NOT {_PULL}',
             'advisor': "m.Channel='assistant'", 'report': "m.Channel='report'", 'note': "m.Channel='own'", 'ticket': _in_list('m.Channel', TICKET)}
PLACE_KINDS = ('source', 'setting', 'connector', 'skill', 'hub', 'page', 'person')
DAYS = {'today': (0, None), 'yesterday': (1, 0), 'week': (6, None), 'month': (29, None)}
STATE_SQL = {'open': "Status NOT IN ('done','dropped')", 'closed': "Status='done'"}


def read(q: str) -> tuple:
    """(the plain words, {key: [values]}) of what was typed."""
    f = {}
    def take(m):
        k, v = m[1].lower(), _fold(m[2] if m[2] is not None else m[3]).strip()
        if k == 'done': k, v = ('today', 'done') if v == 'today' else ('', '')
        elif k == 'is': v = 'connector' if v == 'connection' else v; k = 'state' if v in STATE_SQL else 'kind' if v in MSG_KINDS or v in ('task', *PLACE_KINDS) else ''
        elif k == 'when' and v not in DAYS: k = ''
        if k == 'today': f.setdefault('state', []).append('closed'); f.setdefault('when', []).append('today')
        elif k and v: f.setdefault(k, []).append(v)
        return ' '
    return ' '.join(_TOKEN.sub(take, str(q or '')).split()), f


def _span(col: str, days) -> tuple:
    """`col` inside any of the days asked for, as SQL and its values - the stamps are local 'YYYY-MM-DD HH:MM:SS' text."""
    day, out, p = lambda n: (datetime.now() - timedelta(days=n)).strftime('%Y-%m-%d'), [], []
    for lo, hi in (DAYS[d] for d in days):
        out.append(f'({col} >= ?' + (f' AND {col} < ?)' if hi is not None else ')')); p += [day(lo)] + ([day(hi)] if hi is not None else [])
    return f"({' OR '.join(out)})", p


def _mail_where(store, f: dict, task=False) -> tuple:
    """The filters as conditions on a message `m` - who from, on which channel, and (not where a task asks for its own mail) its day, its kind
    and how its task stands."""
    w, p = [], []
    if f.get('in'): w.append(f"m.Channel IN ({','.join('?' * len(f['in']))})"); p += f['in']
    if f.get('from'):
        one = lambda who: ' AND '.join("tq_fold(IFNULL(m.FromName,'') || ' ' || IFNULL(m.FromEmail,'')) LIKE ? ESCAPE '\\'" for _ in who.split())
        w.append(' OR '.join(f'({one(who)})' for who in f['from'])); p += [store._like_pat(x) for who in f['from'] for x in who.split()]
    if not task:
        if f.get('when'): sql, d = _span('IFNULL(m.SentAt, m.CreatedAt)', f['when']); w.append(sql); p += d
        if ks := [MSG_KINDS[k] for k in f.get('kind', ()) if k in MSG_KINDS]: w.append(' OR '.join(f'({k})' for k in ks))
        if f.get('state'): w.append(f"m.TaskId IN (SELECT TaskId FROM task WHERE {' OR '.join(STATE_SQL[x] for x in f['state'])})")
    return [f'({x})' for x in w], p


def task_ids(store, f: dict):
    """The tasks the filters leave - None where they narrow nothing."""
    w, p = [], []
    if f.get('state'): w.append(f"({' OR '.join('t.' + STATE_SQL[x] for x in f['state'])})")
    if f.get('status'): w.append('tq_fold(t.Status) LIKE ?'); p.append(f['status'][-1] + '%')
    if f.get('in') or f.get('from'):
        mw, mp = _mail_where(store, f, task=True); w.append(f"t.TaskId IN (SELECT m.TaskId FROM message m WHERE {' AND '.join(mw)})"); p += mp
    if f.get('when'):
        # a closed task's day is the day it was closed; any other's, the day it began, was closed or was last written to
        cols = ['t.ClosedAt'] if f.get('state') == ['closed'] else ['t.CreatedAt', 't.ClosedAt']
        spans = [_span(c, f['when']) for c in cols]
        if len(cols) > 1:
            sql, d = _span('IFNULL(m.SentAt, m.CreatedAt)', f['when']); spans.append((f't.TaskId IN (SELECT m.TaskId FROM message m WHERE {sql})', d))
        w.append(f"({' OR '.join(x for x, _ in spans)})"); p += [v for _, d in spans for v in d]
    return {r['TaskId'] for r in store._rows(f"SELECT t.TaskId FROM task t WHERE {' AND '.join(w)}", p)} if w else None


def _tasks(store, q: str, words, f: dict, within=None, n: int = None) -> tuple:
    # EVERY MATCH IS ORDERED ON A LIGHT READ, and only the few drawn are read whole (2026-12-25): each match's review, run, note and sources were
    # gathered to be counted and thrown away
    ids, asked = within, _ids(words) | named(q)
    if words: ids = store.search_ids([q], True)[0]; ids = ids if within is None else ids & within
    if not f: ids |= asked
    # None means the filters did not restrict task IDs. An empty set means they matched none.
    if ids is not None and not ids: return [], 0
    by_id = f" AND TaskId IN ({','.join(str(int(i)) for i in ids)})" if ids is not None else ''
    ts = store._rows("SELECT TaskId, Title, Status, UpdatedAt, CreatedAt, ClosedAt FROM task WHERE IFNULL(SourceRef,'') <> 'assistant:dock'" + by_id)
    # the id typed first, then open before closed, a title naming every word before one matched only through its mail, newest first
    shut_only = f.get('state') == ['closed']
    ts.sort(key=lambda t: str((shut_only and t.get('ClosedAt')) or t.get('UpdatedAt') or t.get('CreatedAt') or ''), reverse=True)
    ts.sort(key=lambda t: (t['TaskId'] not in asked, t.get('Status') in CLOSED, not all(_in(t.get('Title'), w) for w in words)))
    order = [t['TaskId'] for t in ts[:n or (N_KIND if f else N_TASKS)]]
    whole = {t['TaskId']: t for t in store.list_tasks(ids=order)}
    top, mail = [whole[i] for i in order if i in whole], {}
    for r in store._rows(f"SELECT TaskId, Channel, SourceName, Subject, FromName, FromEmail, ExternalId, SourceLink, Direction, SentAt, CreatedAt FROM message WHERE TaskId IN "
                         f"({','.join('?' * len(top))})", [t['TaskId'] for t in top]) if top else []:
        mail.setdefault(r['TaskId'], []).append(r)
    # THE RAIL'S OWN ROW RIDES ON A TASK STILL ON IT (the audit, 2026-11-15: a hit read "reply · email · 1m ago" beside a rail row that said
    # "ready to send" and 6h - the task's kind and when its row was last written, which is nobody's question). The page says such a hit
    # with the rail's own functions (searchHits.meta, hitAge) off this row - the rail as last built, never a build for a search
    from . import funnel
    rail = {}
    for i in (funnel.cached_pile(store) or {}).get('items') or ():
        if i.get('tid'): rail.setdefault(i['tid'], i)
    # ...AND A CLOSED ONE SAYS WHEN IT ARRIVED (processing_unread.arrival, the rail's one clock): picked, it comes back onto the rail by that
    # clock (funnel.bring_back), and the page draws its row there at the click - never at the foot of Tasks, moved when the rail read lands
    from .processing_unread import arrival
    shut = [t['TaskId'] for t in top if t.get('Status') in CLOSED]
    back = store.reopens(shut) if shut else {}
    return [{'type': 'task', 'id': f"task:{t['TaskId']}", 'tid': t['TaskId'], 'ref': task_ref(t['TaskId']), 'title': t.get('Title') or '',
             'sub': came(store, t['TaskId'], mail.get(t['TaskId'], [])), 'when': t.get('ClosedAt') or t.get('UpdatedAt') or t.get('CreatedAt'),
             'status': t.get('Status'), 'snippet': snippet(t.get('Summary'), words, 120),
             'why': _task_why(t, words, mail.get(t['TaskId'], [])),
             **({'row': rail[t['TaskId']]} if t['TaskId'] in rail and t.get('Status') not in CLOSED else {}),
             **({'arrived_at': arrival(store, t, mail.get(t['TaskId'], []), back.get(t['TaskId']))} if t.get('Status') in CLOSED else {})} for t in top], len(ts)


# WHERE A TASK CAME FROM, IN HIS WORDS (walk 8, 2026-11-20: a closed task's hit read "general · assistant · closed" - its kind and source,
# Taskuary's own codes): whom its mail is from, else his own ask
def came(store, tid: int, mail=None) -> str:
    if mail is None: mail = store._rows("SELECT FromName, FromEmail, Direction FROM message WHERE TaskId=?", (int(tid),))
    who = list(dict.fromkeys(m.get('FromName') or m.get('FromEmail') for m in mail if m.get('Direction') != 'out' and (m.get('FromName') or m.get('FromEmail'))))
    return 'your ask' if not who else f"from {', '.join(who[:2])}" + (f' and {len(who) - 2} more' if len(who) > 2 else '')


def _who(store, m: dict) -> str:
    """A WhatsApp sender by name, else by number - the bare number the poller signs a nameless line with is not a name."""
    who = m.get('FromName') or m.get('FromEmail') or ''
    if m.get('Channel') != 'whatsapp' or not str(m.get('FromEmail') or '').startswith('whatsapp:'): return who
    jid = str(m['FromEmail'])[9:] + '@s.whatsapp.net'
    return (wanames.name_of(store, jid) or ('' if wanames.bare(m.get('FromName'), jid) else m['FromName'])
            or wanames.phone(jid) or who)


def _wa_ids(store, q: str) -> list:
    """WhatsApp lines found by WHO they are with - a person's name or number, a group's name (wanames.matches) - never the JID
    typed. Newest first, ahead of the index's matches, which know only the name each line was signed with."""
    q = str(q or '').strip()
    if not q: return []
    jids = [j for j, n in wanames.names(store).items() if wanames.matches(q, j, n)]
    conds, p = [], []
    if jids: conds.append(f"ConversationId IN ({','.join('?' * len(jids))})"); p += [f'whatsapp:{j}' for j in jids]
    if wanames.is_phone_query(q):
        d = wanames.digits(q); d = d[2:] if d.startswith('00') else d.lstrip('0') or d
        conds.append("(ConversationId LIKE ? AND ConversationId LIKE '%@s.whatsapp.net') OR FromEmail LIKE ?"); p += [f'whatsapp:%{d}%'] * 2
    if not conds: return []
    return [r['MessageId'] for r in store._rows(f"SELECT MessageId FROM message WHERE Channel='whatsapp' AND ({' OR '.join(conds)}) "
                                                'ORDER BY SentAt DESC LIMIT ?', (*p, N_MSGS * 6))]


TITLE, HEAD = "IFNULL(TriageTitle,'')", "IFNULL(Subject,'') || ' ' || IFNULL(FromName,'') || ' ' || IFNULL(FromEmail,'')"
def _message_ids(store, words, only=((), ())) -> list:
    where, p = list(only[0]), list(only[1])
    # ...no word typed: the newest of what the filters leave - never a thread's earlier mail read in only as its context
    if not words: return [r['MessageId'] for r in store._rows(f"SELECT m.MessageId FROM message m WHERE {' AND '.join([*where, 'm.Status IS NOT ?'])} "
                                                              'ORDER BY m.SentAt DESC LIMIT ?', (*p, 'context', N_MSGS * 6))]
    pat = [f'%{w.lower()}%' for w in words]
    like = lambda cols: ' AND '.join(f"lower({cols}) LIKE ?" for _ in pat)
    # ...BY THE TITLE ITS ROW WEARS FIRST (the walk, 2026-11-18: "Nothing matches" for an FYI row's own words, with the row behind the dialog):
    # the rail names a message by triage's title (funnel.says), which the full-text index never held
    titled = [r['MessageId'] for r in store._rows(f"SELECT m.MessageId FROM message m WHERE {' AND '.join(['m.TriageTitle IS NOT NULL', like(TITLE), *where])} "
                                                  'ORDER BY m.SentAt DESC LIMIT ?', (*pat, *p, N_MSGS * 6))]
    ids = store.message_search(words, limit=N_MSGS * 6, prefix=True, only=(where, p))
    # no full-text index on this SQLite: the subject and the sender, scanned - slower, never nothing
    if ids is None:
        ids = [r['MessageId'] for r in store._rows(f"SELECT m.MessageId FROM message m WHERE {' AND '.join([like(HEAD), *where])} "
                                                   'ORDER BY m.SentAt DESC LIMIT ?', (*pat, *p, N_MSGS * 6))]
    from .reports import superseded
    ids = list(dict.fromkeys([*titled, *ids]))
    gone = superseded(store, ids)
    return [i for i in ids if i not in gone]


def _messages(store, words, first=(), only=((), ()), n: int = N_MSGS) -> tuple:
    had = set(first)
    ids = [*first, *(i for i in _message_ids(store, words, only) if i not in had)]
    # every match is counted, by thread and kind, from one light read - only the rows shown are read whole
    rows = {r['MessageId']: r for r in store._rows(
        f"SELECT MessageId, ConversationId, Channel, SourceLink FROM message WHERE MessageId IN ({','.join('?' * len(ids))})", ids)} if ids else {}
    out, seen, totals = [], {}, {}
    for mid in ids:
        r = rows.get(mid)
        if not r: continue
        conv = r.get('ConversationId') or f'mid:{mid}'
        # one row per thread - its best-matching message - with how many more in it matched
        if conv in seen:
            if seen[conv]: seen[conv]['more'] += 1
            continue
        seen[conv] = None
        m = store.get_message(mid) if len(out) < n else None
        k = kind_of(m or r); totals[k] = totals.get(k, 0) + 1
        if not m: continue
        t = store.get_task(m['TaskId']) if m.get('TaskId') else None
        hit = {'type': k, 'id': f'msg:{mid}', 'mid': mid, 'title': _title(m), 'who': _who(store, m),
               'where': _where(m, store), 'channel': m.get('Channel'), 'when': m.get('SentAt') or m.get('CreatedAt'), 'link': m.get('SourceLink'),
               'snippet': snippet(m.get('OwnText') or m.get('BodyText'), words), 'more': 0,
               'tid': t['TaskId'] if t else None, 'ref': task_ref(t['TaskId']) if t else None, 'status': t.get('Status') if t else None}
        shows = f"{hit['title']} {hit['who']} {hit['where']} {hit['snippet']}"
        hit['why'] = next((f"from {m['FromEmail']}" for w in words if not _in(shows, w) and _in(m.get('FromEmail'), w)), '')
        seen[conv] = hit; out.append(hit)
    # the index was asked for so many: a list that filled it may have more behind it
    return out, totals, len(ids) >= N_MSGS * 6


def _sources(store, words, q: str = '', *, include_reports: bool = True) -> list:
    lw, known, q = [w.lower() for w in words], wanames.names(store), q or ' '.join(words)
    out = []
    for s in store.list_sources():
        # named as the rail's filter names it (FeedView's source picker): a report by its title, the scheduled Advisor
        # under the channel its posts arrive on - so a picked source lands on a filter that exists
        try: cfg = json.loads(s.get('ConfigJson') or '{}') or {}
        except ValueError: cfg = {}
        ch = 'assistant' if s.get('Channel') == 'report' and cfg.get('type') == 'assistant' else s.get('Channel') or ''
        if ch == 'report' and not include_reports: continue
        name = (cfg.get('title') or s.get('Address') or '') if s.get('Channel') == 'report' else s.get('Address') or ''
        if ch == 'whatsapp' and wanames.is_jid(name):
            # a WhatsApp chat by its name or number - its JID is the small line under it, never what finds it
            title = wanames.label(name, wanames.name_of(store, name, known))
            if wanames.matches(q, name, title) or all(w in f'{title} {ch}'.lower() for w in lw):
                out.append({'type': 'source', 'id': f"src:{ch}:{name}", 'title': title, 'sub': name, 'channel': ch, 'pick': f'src:{ch}:{name}'})
            continue
        if all(w in f'{name} {ch}'.lower() for w in lw):
            out.append({'type': 'source', 'id': f"src:{ch}:{name}", 'title': name, 'channel': ch, 'pick': f'src:{ch}:{name}', 'source': s['SourceId']})
    return out


# the Settings page keeps these two rows hidden (SettingsView HIDDEN): the values are kept, nothing reads them
_UNSHOWN = {'funnel_hours', 'funnel_max'}


def _words_in(text: str, words) -> bool:
    """Every word starts a word of the text - the mail index's own prefix match, so "mail" is not found inside "Gmail"."""
    t = _fold(text)
    return all(re.search(r'(?<![^\W_])' + re.escape(_fold(w)), t) for w in words)


def _named(title, words) -> int:
    """How well a NAME answers the words: 0 it is or starts with them, 1 it has them all, 2 only its text does (searchHits.nameRank, the same)."""
    return 2 if not _words_in(title, words) else int(not _fold(title).startswith(_fold(' '.join(words))))


def _panel_text(p: dict) -> str: return f"{p['title']} {p['group']} {p['words']}"


def _panels_beyond(knobs, words, hit) -> list:
    """A PANEL IS ADDED, NEVER IN PLACE OF A KNOB (2026-11-10): "where do I change my signature" is the Email signature knob, and the hand
    signature panel beside it took the Assistant's link. `knobs` - (label, text) of the settings the words found - answer first: a panel
    is left out when one knob has every word the panel has and its label names as many of them as the panel's heading does. So it
    joins for a word only it has ("password": the vault, "hand signature") or when its heading says more ("saved sign" is Saved
    sign-ins, not Email signature). `hit(text, [word])` is the caller's own match.
    ...AND A PANEL WHOSE OWN WORDS HOLD A WORD TYPED IS NEVER DROPPED (the owner, 2026-11-10: "login" found two settings and not Saved
    sign-ins): it joins BEHIND the knobs that cover it - `behind`, their labels - so the knob still leads ("where do I change my signature")."""
    named, has = (lambda t: sum(hit(t, [w]) for w in words)), (lambda t: {w for w in words if hit(t, [w])})
    by = lambda p: [l for l, t in knobs if has(t) >= has(_panel_text(p)) and named(l) >= named(p['title'])]
    return [(k, p, b) for k, p in settings_schema.panels().items() if not (b := by(p)) or any(hit(p['words'], [w]) for w in words)]


def _settings(words) -> list:
    out = []
    for k, m in settings_schema.knobs().items():
        if k in _UNSHOWN or not _words_in(f"{m['label']} {m['group']} {m.get('desc') or ''} {m.get('help') or ''}", words): continue
        out.append({'type': 'setting', 'id': f'set:{k}', 'title': m['label'], 'where': f"Settings · {m['group']}",
                    'snippet': snippet(m.get('desc') or m.get('help'), words, 120), 'rank': _named(m['label'], words),
                    'href': settings_schema.href(k)})
    # ...and what a section draws as a PANEL, by the words the schema keeps for it: "password" found no saved sign-ins (2026-11-10)
    found = {h['id'] for h in out}
    knobs = [(m['label'], f"{m['label']} {m['group']} {m.get('desc') or ''} {m.get('help') or ''}")
             for k, m in settings_schema.knobs().items() if f'set:{k}' in found]
    for k, p, behind in _panels_beyond(knobs, words, _words_in):
        if not _words_in(_panel_text(p), words): continue
        out.append({'type': 'setting', 'id': f'set:{k}', 'title': p['title'], 'where': f"Settings · {p['group']}", 'snippet': '',
                    'rank': 2 if behind else _named(p['title'], words), 'href': settings_schema.href(k, p['group'])})
    return sorted(out, key=lambda h: h.pop('rank'))


def _connectors(store, words) -> list:
    on = {str(c.get('Type') or '') for c in connectorcatalog.connected(store)}     # "connected" as the card says it (connectorcatalog.state)
    out = []
    for c in connectorcatalog.cards():
        title = c.get('title') or c['type']
        if not _words_in(' '.join([c['type'], title, c.get('group') or '', c.get('desc') or '', *(c.get('match') or [])]), words): continue
        out.append({'type': 'connector', 'id': f"con:{c['type']}", 'title': title, 'where': ' · '.join(x for x in ('Connections', c.get('group')) if x),
                    'sub': 'connected' if c['type'] in on else 'planned' if c.get('planned') else 'not connected',
                    'snippet': snippet(c.get('desc'), words, 120), 'href': f"#connector={quote(c['type'], safe='')}",
                    'rank': (min(_named(title, words), _named(c['type'], words)), c['type'] not in on, bool(c.get('planned')))})
    return sorted(out, key=lambda h: h.pop('rank'))


# ── THE APP, INDEXED (the owner, 2026-10-20: "index the entire app so it can pull up anything from connectors/settings or anything
# correctly") ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
# One list of everything the app can bring up, each with the link that opens it - the same registries the pages draw from: the places
# (words.json), every setting (the schema, held in view by its &key), every catalogue card and the owner's own cards by name, the
# reports and workflows, the documents. The Assistant asks it (app.find) and links what it picked; nothing is pasted into a turn.
# Ranked, not filtered: a word in a NAME counts three times what it does anywhere else, and a word counts by how RARE it is in the
# index (log N/df) - so "turn off the sound" finds the sound knob by "sound", and "the" and "off", in half the rows, weigh nearly nothing.
def _stem(w: str) -> str: w = _fold(w); return w[:-2] if len(w) >= 7 else w.rstrip('s') if len(w) > 3 else w      # "signature" is never Signal
# a short word is a whole word ("my" is never MySQL, "ap" is AP ageing); a longer one starts a word, the mail index's prefix match
def _hit(w: str, t: str) -> bool: return re.search(r'(?<![^\W_])' + re.escape(w) + (r'(?![^\W_])' if len(w) <= 3 else ''), t) is not None
# the pages words.json has no sentence for, by the links the canvas opens (canvasLinks.js)
PAGES = (('the Hub', '#hub', 'hub company knowledge handbook'), ('Reports', '#report=', 'reports'), ('New report', '#report=new', 'new report'),
         ('New workflow', '#report=new-agent', 'new workflow'))


def _app_rows(store) -> list:
    from . import words as places
    # ...a page by what it holds too (words.json `does`): "install the new version" named no page, and Updates was found only by "update"
    # ...and a place that IS a settings panel (Saved sign-ins) is that panel's one row, below - found by the words the schema keeps for it
    panel = lambda k, p: settings_schema.href(k, p['group'])
    own = {panel(k, p) for k, p in settings_schema.panels().items()}
    rows = [{'type': 'place', 'title': p['name'], 'rest': f"{k} {p.get('does') or ''}", 'href': p['href'], 'key': k}
            for k, p in places.PLACES.items() if p.get('href') and p['href'] not in own]
    rows += [{'type': 'place', 'title': t, 'rest': w, 'href': h, 'key': w.split()[0]} for t, h, w in PAGES]
    rows += [{'type': 'setting', 'title': m['label'], 'where': f"{places.name('settings')} → {m['group']}", 'rest': f"{m['group']} {m.get('desc') or ''} {m.get('help') or ''} {k}",
              'href': settings_schema.href(k)}
             for k, m in settings_schema.knobs().items() if k not in _UNSHOWN]
    rows += [{'type': 'setting', 'panel': k, 'title': p['title'], 'where': f"{places.name('settings')} → {p['group']}", 'rest': f"{p['group']} {p['words']}",
              'href': panel(k, p)} for k, p in settings_schema.panels().items()]
    mine, srcs = store.list_connectors(), store.list_sources() if hasattr(store, 'list_sources') else ()
    st = {c.get('ConnectorId'): connectorcatalog.state(c, srcs) for c in mine}     # "connected" as the card says it
    on = {str(c.get('Type') or '') for c in mine if st[c.get('ConnectorId')]['state'] == 'connected'}
    rows += [{'type': 'connector', 'title': c.get('title') or c['type'], 'where': 'Connections', 'boost': c['type'] in on, 'key': c['type'],
              'sub': 'connected' if c['type'] in on else 'planned' if c.get('planned') else 'not connected',
              'rest': ' '.join([c['type'], c.get('group') or '', c.get('desc') or '', *(c.get('match') or [])]),
              'href': f"#connector={quote(c['type'], safe='')}"} for c in connectorcatalog.cards()]
    # ...and the owner's own cards, by the name and account they were given ("my work Outlook"): the card of that type opens
    rows += [{'type': 'connector', 'title': str(c.get('Name') or c.get('Type')), 'where': f"Connections · your {c.get('Type')} card", 'boost': True,
              'sub': st[c.get('ConnectorId')]['line'].lower(), 'rest': f"{c.get('Type')} {c.get('Account') or ''} {c.get('Scope') or ''}",
              'href': f"#connector={quote(str(c.get('Type') or ''), safe='')}"} for c in mine if c.get('Name')]
    return rows + _report_rows(store) + _doc_rows(store)


def _report_rows(store) -> list:
    rows = []
    # A REPORT OPENS AS SEARCH OPENS IT (the owner, 2026-11-03: "open the report should open the report like search"): its newest run, the
    # report itself (#msg=, the card a Search pick puts on the table - read or not, on the rail or off it), its page only when it never ran.
    # The run's own words are part of what finds it, so "the report about overdue invoices" finds the one that says so
    runs = {r['ConversationId']: r for r in store._rows("SELECT m.MessageId, m.ConversationId, m.Subject, m.BodyText, m.SentAt FROM message m JOIN "
                                                         "(SELECT ConversationId c, MAX(MessageId) n FROM message WHERE Channel='report' GROUP BY ConversationId) x "
                                                         "ON m.MessageId = x.n")} if hasattr(store, '_rows') else {}
    for s in store.list_sources():
        if s.get('Channel') != 'report': continue
        try: cfg = json.loads(s.get('ConfigJson') or '{}') or {}
        except ValueError: cfg = {}
        run = runs.get(f"report:{s['SourceId']}")
        rows.append({'type': 'report', 'title': cfg.get('title') or s.get('Address') or 'report', 'where': 'Reports',
                     'rest': f"report workflow {cfg.get('type') or ''} {(run or {}).get('Subject') or ''} {str((run or {}).get('BodyText') or '')[:400]}",
                     'href': f"#msg={run['MessageId']}" if run else f"#report={s['SourceId']}", 'page': f"#report={s['SourceId']}",
                     **({'sub': f"last run {str(run.get('SentAt') or '')[:16]}", 'at': run.get('SentAt')} if run else {})})
    return rows


def _doc_rows(store) -> list:
    from . import words as places
    try: docs = store.doc_names()
    except Exception: docs = []
    return [{'type': 'document', 'title': d.upper() + '.md' if re.fullmatch(r'[a-z]+', d) else d, 'where': places.name('docs'), 'rest': f'{d} document doc', 'key': d,
              # ...LEARNED.md is About you's Memory, read as sentences (2026-11-06)
              'href': places.href('memory') if d == 'learned' else places.href('docs') + (f'&doc={d}' if re.fullmatch(r'\w+', d) else '')} for d in docs]


def places(store, q: str, n: int = 8) -> list:
    """The app's places that best answer `q`, best first, each with its link."""
    import math
    said = [_fold(w) for w in re.findall(r'[\w@.\-]+', str(q or '')) if len(w) > 1 or w.isdigit()]
    words = list(dict.fromkeys(_stem(w) for w in said))
    # the app's own name says which app, not which place in it: "reinstall taskuary" is Updates, not the built-in dashboard that
    # wears the name (Taskuary at a glance) - unless it is all that was asked
    words = [w for w in words if w != _stem('taskuary')] or words
    rows = _app_rows(store)
    if not words or not rows: return []
    texts = [(_fold(r['title']), _fold(f"{r['title']} {r.get('where') or ''} {r['rest']}")) for r in rows]
    weight = {w: math.log((len(rows) + 1) / (1 + sum(_hit(w, t) for _, t in texts))) for w in words}
    score = lambda nt: sum(weight[w] * (3 if _hit(w, nt[0]) else 1 if _hit(w, nt[1]) else 0) for w in words)
    seen = set()      # one row per thing: the catalogue lists a few cards twice, and a place two names for one link
    rows_ = [(nt, r) for nt, r in zip(texts, rows) if not ((r['href'], r['title']) in seen or seen.add((r['href'], r['title'])))]
    # ...a panel only beside the settings the words found, never in their place (_panels_beyond)
    hit = lambda t, ws: all(_hit(w, _fold(t)) for w in ws)
    knobs = [(r['title'], nt[1]) for nt, r in rows_ if r['type'] == 'setting' and not r.get('panel') and score(nt) > 0]
    beyond = {k: b for k, _, b in _panels_beyond(knobs, words, hit)}
    rows_ = [(nt, r) for nt, r in rows_ if not r.get('panel') or r['panel'] in beyond]
    # ...one that joins behind knobs ranks just under the lowest of them
    under = {k: min(score(nt) for nt, r in rows_ if r['type'] == 'setting' and not r.get('panel') and r['title'] in b) for k, b in beyond.items() if b}
    # ...and a word that IS a thing's own key - a card's type ("database", "imap"), a document's name ("learned"), a page's ("hub") - names it
    exact = lambda r: r.get('key') in said
    # ...and on a tie the app's own place before a catalogue card that shares its name ("the Hub" is the Hub, not the Company Hub connector)
    order = {'place': 0, 'setting': 1, 'report': 2, 'document': 3, 'connector': 4}
    mark = lambda nt, r: score(nt) + (1 if exact(r) else 0)
    scored = sorted(((min(mark(nt, r), under[r['panel']] * 0.999) if r.get('panel') in under else mark(nt, r), r) for nt, r in rows_),
                    key=lambda x: (-round(x[0], 6), not x[1].get('boost'), order.get(x[1]['type'], 5), len(x[1]['title'])))
    top = scored[0][0] if scored else 0
    # what is near the best - a weak echo of one common word is no candidate
    return [{k: v for k, v in r.items() if k not in ('rest', 'boost', 'key', 'panel')} for s, r in scored[:n] if top > 0 and s >= top * 0.35]


# THE AGENT CHAT, SEARCHED (F28, the owner, 2026-11-08): a word only in a line the owner typed, an agent's answer or a draft it left found nothing.
# The conversation only - never a tool's log, never Taskuary's own machinery (store.is_internal, the filter list_comments keeps). A task whose title
# hit is listed already is not listed again; each other task once, by its newest line holding every word, tagged and opened at that line
# (`line`: the chat's own 'comment-<id>', GeneralWorkspace data-tq-chat-line - a draft's is the turn that left it, draft_snapshot)
CHAT_TAG, DRAFTS = 'in agent chat', ('draft_reply', 'draft', 'clarification', 'slot')


def _chat(store, words, skip, within=None) -> tuple:
    from .general import ASSISTANT_TYPE, DOCK_TAG, USER_TYPE, line_words
    from .selfclose import report_of
    from .store import is_internal
    TEXT, SAID = "COALESCE(rv.FinalText, rv.DraftText, '')", "Body || ' ' || COALESCE(Files, '')"
    lk = lambda col: ' AND '.join(f"tq_fold({col}) LIKE ? ESCAPE '\\'" for _ in words)
    pat = [store._like_pat(w) for w in words]
    said = [{**c, 'line': f"comment-{c['CommentId']}", 'Body': report_of(c['Body']) if c['ActorType'] == ASSISTANT_TYPE else line_words(c)}
            # ...his files by their names too (comment.Files, read back by line_words) - a word of the folder they sit in finds nothing (_in below)
            for c in store._rows(f"SELECT CommentId, TaskId, Actor, ActorType, Body, CreatedAt, Files FROM comment WHERE ActorType IN (?,?) "
                                 f"AND {lk(SAID)} "
                                 "ORDER BY CommentId DESC LIMIT 200", (USER_TYPE, ASSISTANT_TYPE, *pat)) if not is_internal(c)]
    drafts = store._rows(f"SELECT rv.TaskId, {TEXT} Body, rv.CreatedAt, (SELECT 'comment-' || s.CommentId FROM draft_snapshot s "
                         f"WHERE s.ReviewId=rv.ReviewId ORDER BY s.Id DESC LIMIT 1) line FROM review rv WHERE rv.Kind IN ({','.join('?' * len(DRAFTS))}) "
                         f"AND rv.Status IN ('pending','approved','edited') AND {lk(TEXT)} ORDER BY rv.ReviewId DESC LIMIT 50",
                         (*DRAFTS, *pat))
    best = {}
    for c in sorted([*said, *({**d, 'ActorType': 'draft'} for d in drafts)], key=lambda c: str(c.get('CreatedAt') or ''), reverse=True):
        if c['TaskId'] not in skip and c['TaskId'] not in best and (within is None or c['TaskId'] in within) and all(_in(c['Body'], w) for w in words): best[c['TaskId']] = c
    out = []
    for tid, c in list(best.items())[:N_TASKS]:
        t = store.get_task(tid)
        # ...never the Assistant's own chat: no task list shows it (store.list_tasks), and its lines carry the card markers it draws by
        if not t or t.get('SourceRef') == DOCK_TAG: continue
        who = 'you' if c['ActorType'] == USER_TYPE else 'a draft' if c['ActorType'] == 'draft' else 'the agent'
        out.append({'type': 'task', 'id': f"chat:{tid}", 'tid': tid, 'ref': task_ref(tid), 'title': t.get('Title') or '', 'status': t.get('Status'),
                    'sub': came(store, tid), 'tag': CHAT_TAG, 'who': who, 'line': c.get('line'), 'when': c.get('CreatedAt'),
                    'snippet': snippet(c['Body'], words, 120), 'why': ''})
    return out, len(best)


def walled(store, reader):
    """hit -> may the agent on task `reader` be shown it: a task by the one check of a task (workstreams.sees), a message by the one of a
    mail read (mailsearch.reader) - its own profile's work alone. No reader: the owner's own search, every hit."""
    from . import mailsearch, workstreams
    if not reader: return lambda h: True
    ok = mailsearch.reader(store, reader)
    return lambda h: workstreams.sees(store, reader, h['tid']) if h.get('tid') else ok(store.get_message(h['mid']) or {}) if h.get('mid') else True


def everything(store, q: str, reader=None, n: int = None) -> dict:
    """The search box's hits for `q` - of `reader`'s profile alone where a task's agent asks (walled), and never `reader` itself, which it
    has, unless it asked for it by its ref. `n`: how many tasks, where not the box's own few."""
    got, ok, mine = _everything(store, q, n), walled(store, reader), named(q)
    return {**got, 'hits': [h for h in got['hits'] if ok(h) and (h.get('tid') in mine or str(h.get('tid') or '') != str(reader))]} if reader else got


def _everything(store, q: str, n: int = None, *, include_report_sources: bool = True) -> dict:
    # a filter word is asked for by name - `is:open` - and "open" typed plain is a word to find, never a task's status (store.search_ids `shown`)
    rest, f = read(q)
    words = [w for w in re.findall(r'[\w@.\-]+', rest) if len(w) > 1 or w.isdigit()]
    if not words and not f: return {'q': q, 'hits': [], 'totals': {}, 'capped': False}
    # +1 (555) 010-0123 is one phone number, not four words to find in a body
    if wanames.is_phone_query(rest): words = [wanames.digits(rest)]
    kinds, narrowed = f.get('kind') or [], any(f.get(k) for k in ('state', 'status', 'in', 'from', 'when'))
    # how a task stands asks for tasks, unless a kind is named beside it: `is:open` is his open tasks, `is:open is:email` the mail on them
    want = lambda k: k in kinds if kinds else k == 'task' or not (f.get('state') or f.get('status'))
    hits, totals, capped = [], {}, False
    if want('task'):
        within = task_ids(store, f)
        tasks, n_tasks = _tasks(store, rest, words, f, within, n)
        chat, n_chat = _chat(store, words, {t['tid'] for t in tasks}, within) if words else ([], 0)
        hits += tasks + chat; totals['task'] = n_tasks + n_chat
    if any(want(k) for k in MSG_KINDS):
        only = _mail_where(store, f)
        msgs, by, capped = _messages(store, words, _wa_ids(store, rest) if not f else (), only, N_KIND if kinds else N_MSGS)
        hits += msgs; totals.update(by)
    if not narrowed:
        cap = lambda k, few: N_KIND if k in kinds else few
        for k, few, find in (('source', N_SRCS, lambda: _sources(store, words, rest, include_reports=include_report_sources)), ('setting', N_PLACES, lambda: _settings(words)),
                             ('connector', N_PLACES, lambda: _connectors(store, words))):
            if want(k): got = find(); hits += got[:cap(k, few)]; totals[k] = len(got)
    return {'q': q, 'hits': hits, 'totals': totals, 'capped': capped}


# THE BOX'S OWN ANSWER, IN ONE READ (2026-12-25): the page asked for the hits and for the people beside them and drew neither until both were in,
# and the people wait on Microsoft's and Google's directories - so every word typed waited on the internet. Everyone Taskuary already knows is
# answered here, off the kept index (peoplesearch.index); a directory is asked on its own, after, and only for a name nobody here has
N_PEOPLE = 4


# ...AND ALL OF THE APP (the owner, 2026-12-25: "there's no search on skills ... reports do not have a search ... we gotta make one unified one"):
# a page's own box found what was on that page and Skills and Reports had none. What only the owner's box shows is found here and never in
# `everything`, which an agent asks too: a skill and a Hub entry are its profile's to read, by their own roads (knowledge.search)
def _skills(words) -> list:
    from . import skills
    return [{'type': 'skill', 'id': f"skill:{b['slug']}", 'title': b['title'], 'sub': '' if b.get('enabled', True) else 'off', 'snippet': snippet(b.get('description') or b['text'], words, 120),
            'href': f"#skill={b['slug']}"}
           for b in skills.list_all() if _words_in(f"{b['title']} {b['slug']} {b.get('description') or ''} {b['text']}", words)]


def _hub(store, words) -> list:
    """The Hub's live entries that carry every word - found as they are written, never by meaning: that is an embedding for every key."""
    rows = store._rows("SELECT LoreId, Topic, Title, Body, Score, UpdatedAt FROM lore WHERE Status='live' ORDER BY Score DESC, UpdatedAt DESC")
    return [{'type': 'hub', 'id': f"hub:{r['LoreId']}", 'title': r['Title'] or '', 'sub': r['Topic'] or '', 'snippet': snippet(r['Body'], words, 120), 'when': r['UpdatedAt'],
            'href': f"#hub&post={r['LoreId']}"} for r in rows if _words_in(f"{r['Title']} {r['Topic']} {r['Body']}", words)]


def _reports(store, words) -> list:
    return [{'type': 'report', 'id': f"report:{r['page']}", 'title': r['title'], 'sub': 'last run' if r.get('at') else 'has not run yet', 'when': r.get('at'), 'href': r['page']}
            for r in _report_rows(store) if _words_in(r['title'], words)]


def _own_cards(store, words) -> list:
    """His own connections by the name and account he gave them - "my work Outlook" is on no catalogue card. One still called what its card is
    called is that card's hit already (_connectors)."""
    srcs, card = store.list_sources(), {c['type']: c.get('title') or c['type'] for c in connectorcatalog.cards()}
    mine = [c for c in store.list_connectors() if _fold(c.get('Name')) not in (_fold(c.get('Type')), _fold(card.get(c.get('Type'))))]
    return [{'type': 'connector', 'id': f"con:{c['ConnectorId']}", 'title': c['Name'], 'where': f"Connections · your {card.get(c.get('Type')) or c.get('Type')} card", 'sub': connectorcatalog.state(c, srcs)['line'].lower(),
             'href': f"#connector={c['ConnectorId']}"} for c in mine if c.get('Name') and _words_in(f"{c['Name']} {c.get('Account') or ''}", words)]


def _pages(store, words) -> list:
    """The app's own pages and sections by name - Settings, Phone & chats, Mail rules - and his documents."""
    from . import words as places
    at = {}
    for name, href in [(p['name'], p.get('href')) for p in places.PLACES.values()] + [(t, h) for t, h, _ in PAGES] + \
            [(f"{places.name('settings')} → {g}", settings_schema.href('', g).split('&key=')[0]) for g in settings_schema.GROUPS] + \
            [(f"{r['where']} → {r['title']}", r['href']) for r in _doc_rows(store)]:
        *where, title = name.split(' → ')
        if href and _words_in(title, words): at.setdefault(href, {'type': 'page', 'id': f'page:{href}', 'title': title[:1].upper() + title[1:], 'sub': ' → '.join(where), 'href': href})
    return list(at.values())


def box(store, q: str) -> dict:
    # The box shows reports separately. Exclude their source rows before applying the source limit.
    got, (rest, f) = _everything(store, q, include_report_sources=False), read(q)
    kinds = f.get('kind') or []
    if (rest or kinds) and not set(f) - {'kind'}:
        words, hits, totals = re.findall(r'[\w@.\-]+', rest), got['hits'], dict(got['totals'])
        for k, few, find in (('page', 4, lambda: _pages(store, words)), ('report', N_PLACES, lambda: _reports(store, words)), ('skill', N_PLACES, lambda: _skills(words)), ('hub', N_PLACES, lambda: _hub(store, words)),
                             ('connector', N_PLACES, lambda: _own_cards(store, words) if words else [])):
            if k in kinds if kinds else rest: more = sorted(find(), key=lambda h: _named(h['title'], words)); hits = more[:N_KIND if kinds else few] + hits; totals[k] = totals.get(k, 0) + len(more)
        got = {**got, 'hits': hits, 'totals': {k: n for k, n in totals.items() if n}}
    if len(rest) < 2 or ('person' not in kinds if kinds else f): return got
    from . import peoplesearch
    found = peoplesearch.plain(list(peoplesearch.index(store)[0].values()), rest, None)
    people = [{'type': 'person', 'id': f"person:{r['to'].lower()}", 'title': r.get('name') or r['to'], 'to': r['to'],
               'company': r.get('company') or peoplesearch.org_of(r['to'])} for r in found[:N_KIND if kinds else N_PEOPLE]]
    return {**got, 'hits': got['hits'] + people, 'totals': {**got['totals'], **({'person': len(found)} if found else {})}}


def suggestable(store) -> dict:
    """What the filter words can name here: the channels something came in on, and the people he writes with most."""
    from . import peoplesearch
    people = sorted(peoplesearch.index(store)[0].values(), key=lambda r: (peoplesearch._rank(r), r['last']), reverse=True)[:200]
    return {'channels': [r['Channel'] for r in store._rows('SELECT Channel, COUNT(*) n FROM message GROUP BY Channel ORDER BY n DESC') if r['Channel']],
            'people': [{'name': r['name'], 'to': r['to']} for r in people if r.get('name')]}


# ── WHAT EARLIER TASKS SETTLED (the owner, 2026-11-05, from Hermes' session_search: search before asking) ─────────────────────────────
# An agent asked the owner for a vendor id, a login route or the account they prefer that an earlier task had already found. Each task's
# ENDING is kept already - its turns' answers (general.ASSISTANT_TYPE) and an agent's filed report (wrapup.REPORTS) - so this reads
# those; nothing new is stored. `loose`: the words of a task's title (any two of its longer words), not words an agent typed (all of them).
N_OUTCOMES, OUTCOME_CHARS = 8, 320


def _settled(row) -> str:
    from .general import ASSISTANT_TYPE
    from .wrapup import report_body
    return str(row['Body'] or '') if row['ActorType'] == ASSISTANT_TYPE else report_body(row['Body']).split('\n\nLAST MESSAGE', 1)[0]


def outcomes(store, words, skip=None, limit: int = N_OUTCOMES, loose: bool = False) -> list:
    """Earlier tasks whose own words or ending match `words`, each with what it settled - its newest ending. Best match first, then newest;
    never the task asking (`skip`) nor one dropped as no task at all."""
    from .general import ASSISTANT_TYPE
    from .routing import tokens
    ws = list(dict.fromkeys(w for w in tokens(' '.join(words) if isinstance(words, (list, tuple)) else words) if not loose or len(w) >= 4))[:8]
    if not ws: return []
    need = min(2, len(ws)) if loose else len(ws)
    hay = "lower(IFNULL(t.Title,'') || ' ' || IFNULL(t.Summary,'') || ' ' || IFNULL(c.Body,''))"
    rows = store._rows(f"SELECT c.CommentId, c.TaskId, c.ActorType, c.Body, c.CreatedAt, t.Title, t.Summary, t.Status, t.ClosedAt FROM comment c "
                       f"JOIN task t ON t.TaskId=c.TaskId WHERE (c.ActorType=? OR c.Body LIKE 'AGENT REPORT%') "
                       f"AND t.Status<>'dropped' AND c.TaskId<>? AND ({' OR '.join(f'{hay} LIKE ?' for _ in ws)}) ORDER BY c.CommentId DESC LIMIT 400",
                       (ASSISTANT_TYPE, int(skip or 0), *[f'%{w}%' for w in ws]))
    best = {}
    for r in rows:
        if r['TaskId'] in best: continue
        said = ' '.join(_settled(r).split())
        if not said: continue
        text = f"{r.get('Title') or ''} {r.get('Summary') or ''} {said}".lower()
        n = sum(w in text for w in ws)
        if n >= need: best[r['TaskId']] = (n, r, said)
    top = sorted(best.values(), key=lambda x: (-x[0], -x[1]['CommentId']))[:limit]
    # ...EACH AS IT STANDS NOW, ITS ENDING DATED (the walk, 2026-12-10: "the reply is waiting for your approval", a task's last words, was read
    # as its state days after that reply went): `now` is taskstate.now, `when` the day those words were said
    from .taskstate import now
    return [{'tid': r['TaskId'], 'ref': task_ref(r['TaskId']), 'title': r.get('Title') or '', 'status': r.get('Status') or '',
             'when': str(r.get('CreatedAt') or '')[:10], 'now': now(store, r['TaskId']),
             'settled': said[:OUTCOME_CHARS] + ('…' if len(said) > OUTCOME_CHARS else '')} for _, r, said in top]


def says_outcomes(hits: list) -> str:
    "The outcomes as an agent reads them: one line each, the task first - '' with none."
    if not hits: return ''
    return ("WHAT EARLIER TASKS SETTLED (each one's own ending - what it found and did):\n"
            + '\n'.join(f"- {h['ref']} ({'; '.join(x for x in (h['status'], *h['now'].get('waiting', ()), h['now'].get('went')) if x)}) {h['title']}, "
                        f"said {h['when']}: {h['settled']}" for h in hits))
