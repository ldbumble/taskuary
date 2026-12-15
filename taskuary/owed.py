"""WHAT IS OWED, AND TO WHOM: one ledger kept by plain code (the owner approved the design, 2026-12-12).

Measured on a real store over thirty days: a second person's ask on a task was never answered because the first asker was; a fix went live and
the person who reported it was last told "pending deployment"; "checking.." went to someone and nobody came back to them. Each road that asked
"was a reply sent after their message?" read it its own way - per THREAD, by its last word - so an answer to one person on a thread counted as
an answer to everyone on it, and a promise lived as a line nothing acted on. Here it is one row per thing owed, kept by the acts themselves:

  OPENS   'ask'      a person's message that triage, reading it as it arrived, called an ask of him (no new model call; a system, a list, a
                     no-reply address opens nothing - the stored sender class)
          'promise'  his own sent words read once as a promise (sentjudge, the one reading of what he sent)
          'card'     a card's sent words read once as a promise as they left (asks.watch_reply) - the agent's "pending X", said to the person
  CLOSES  'ask'      evidence tied to THAT request (design rule 1, identity never a match - a reply to Erin on one task closed her ask on
                     another): a message of his whose source is its message (a card's review, a quote, its In-Reply-To); naming none, on
                     its own thread the one open ask of each person it went to (a chat line with no addresses: of its chat) - two open
                     there is ambiguous, and stays open. A draft, an approval, a failed send or a line only inside Taskuary answers nobody
          a promise  the message that delivers it (sentjudge's `delivers`)
          any        his "Not owed" on the opening page
  His Mark done or close resolves the task's asks, as his no - never an answer that went; its promises are still owed (the owner, 2026-12-13).

A row's due day is a check-back on the task it was made on (checkback.set_check - one on a closed task reopens it), never a task of its own.
It feeds facts, never instructions: the lines of a task (memory.of_task, the one block every road hands its agent) and the opening page."""
import json
from datetime import datetime, timedelta
from loguru import logger
from .store import _now, task_ref

ASKING = ('task', 'reply_only')          # triage's intents that want something of him (assistant.ASKING reads this)
KINDS = ('ask', 'promise', 'card')
DAYS = 30                                 # the window the scores read
INSIDE = ('own', 'report', 'assistant')   # Taskuary's own voices: a line of theirs neither asks him nor answers anyone
HIS = ('owner', 'web')                    # the actors of his own press: his Mark done or close resolves the task's asks


def _table(store):
    if getattr(store, '_owed_ok', None) is store.cx: return
    with store.lock:
        store.cx.execute('CREATE TABLE IF NOT EXISTS owed (OwedId INTEGER PRIMARY KEY, TaskId INTEGER, Mid INTEGER, Who TEXT, Name TEXT, What TEXT, '
                         'OpenedBy TEXT, Ref TEXT, Thread TEXT, Since TEXT, Due TEXT, ClosesWhen TEXT, ClosedAt TEXT, ClosedBy TEXT, UNIQUE(OpenedBy, Ref, Who))')
        for c in ('TaskId', 'Who', 'ClosedAt'): store.cx.execute(f'CREATE INDEX IF NOT EXISTS owed_{c.lower()} ON owed({c})')
        store.cx.commit()
    store._owed_ok = store.cx


def _ts(s) -> str: return str(s or '')[:19].replace('T', ' ')
def _day(s) -> str:
    try: return datetime.fromisoformat(_ts(s)).strftime('%a %d %b')
    except ValueError: return str(s or '')[:10]
def _addrs(m: dict) -> list:
    "Whom a message went to, To and Cc, lowercased - [] for a chat line, which goes to its chat."
    try: r = json.loads(m.get('RecipientsJson') or 'null') or {}
    except (TypeError, ValueError): r = {}
    r = r if isinstance(r, dict) else {'to': r if isinstance(r, list) else []}
    return [a for a in dict.fromkeys(str(x.get('email') if isinstance(x, dict) else x).strip().lower() for k in ('to', 'cc') for x in r.get(k) or []) if '@' in a]
def own(m: dict) -> bool: return m.get('Status') == 'context' or m.get('Direction') == 'out' or m.get('Channel') == 'own'
def inside(m: dict) -> bool: return str(m.get('Channel') or '') in INSIDE
def _meta(m: dict) -> dict:
    try: d = json.loads((m or {}).get('MailMetaJson') or '{}')
    except (TypeError, ValueError): d = {}
    return d if isinstance(d, dict) else {}


def _open(store, kind, who, name, what, ref, tid=None, mid=None, thread=None, since=None, due=None) -> int | None:
    if kind not in KINDS: raise ValueError(f'not a kind of owed: {kind}')
    _table(store)
    with store.lock:
        cur = store.cx.execute('INSERT OR IGNORE INTO owed (TaskId,Mid,Who,Name,What,OpenedBy,Ref,Thread,Since,Due,ClosesWhen) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                               (int(tid) if str(tid or '').isdigit() else None, mid, str(who or '').strip().lower(), ' '.join(str(name or '').split())[:120],
                                ' '.join(str(what or '').split())[:200], kind, str(ref), thread, _ts(since) or _now(), due or None,
                                'reply' if kind == 'ask' else 'delivered'))
        store.cx.commit()
    return cur.lastrowid if cur.rowcount else None


def _close(store, where: str, args: tuple, by: str, at=None) -> int:
    "Rows closed - and a promise's check-back off its task with it: delivered or put down, there is nothing left to look for (checkback.drop)."
    _table(store)
    with store.lock:
        kept = store.cx.execute(f"SELECT OwedId, TaskId FROM owed WHERE ClosedAt IS NULL AND OpenedBy<>'ask' AND TaskId IS NOT NULL AND {where}", args).fetchall()
        n = store.cx.execute(f'UPDATE owed SET ClosedAt=?, ClosedBy=? WHERE ClosedAt IS NULL AND {where}', (_ts(at) or _now(), by, *args)).rowcount
        store.cx.commit()
    if n: store._poke('owed-changed')
    from . import checkback
    for r in kept: checkback.drop(store, r['TaskId'], f"o{r['OwedId']}")
    return n


def _source(store, m: dict) -> int | None:
    "The message `m` answers, by what it names itself: its card's (the review it was sent from), its quote's, its In-Reply-To's - None for none."
    meta, rt = _meta(m), _meta(m).get('reply_to')
    if str(meta.get('review') or '').isdigit():                       # ...a card's own send (channels.record_sent): the mail its card answers
        return (store._one('SELECT COALESCE(AnswersMid, MessageId) Mid FROM review WHERE ReviewId=?', (int(meta['review']),)) or {}).get('Mid')
    if isinstance(rt, dict) and rt.get('ext') and (x := store.message_by_external(rt['ext'])): return x['MessageId']
    if not (ref := next(reversed(meta.get('refs') or []), None)): return None
    from .store import meta_expr
    return (store._one(f"SELECT MessageId FROM message WHERE {meta_expr('mid')}=? OR ExternalId=? ORDER BY MessageId DESC LIMIT 1", (ref, ref)) or {}).get('MessageId')


def _answers(store, m: dict, ref: str = None) -> list:
    """The open asks his message `m` answers: the ask whose message is its source; naming none that is an ask, on its own thread the ONE open
    ask of each person it went to (an addressless chat line: the one of its chat) - two there is ambiguous, and both stay open. `ref`: asks
    already closed by `m` count in that, as they stood when it landed (an ask read in after its answer)."""
    _table(store)
    to, at, cid, src = _addrs(m), _ts(m.get('SentAt')) or _now(), m.get('ConversationId'), _source(store, m)
    def fit(r): return r['Since'] <= at and (not to or r['Who'] in to)
    if src and (named := store._rows("SELECT * FROM owed WHERE OpenedBy='ask' AND Mid=?", (int(src),))): return [r for r in named if not r['ClosedAt'] and fit(r)]
    # ...a reply of his with no recipients kept (one read back inside its thread's chain) answers on that thread as any does: its thread is its
    # addressee - holding it to none left every such answer standing as owed
    by = {}
    for r in store._rows(f"SELECT o.*, {_LIVE} Task FROM owed o WHERE OpenedBy='ask' AND Thread=? AND (ClosedAt IS NULL OR ClosedBy=?)", (cid, ref)) if cid else []:
        if m.get('TaskId') and r['Task'] and m['TaskId'] != r['Task']: continue
        if fit(r): by.setdefault(r['Who'] if to else '', []).append(r)
    return [g[0] for g in by.values() if len(g) == 1 and not g[0]['ClosedAt']]


def _answered(store, oid: int, r: dict) -> str | None:
    "The ref of a message of his, stored before ask `oid` was read in, that answers it (_answers) - None when none does."
    hdr = _meta(store.get_message(r['Mid']) or {}).get('mid')
    for x in store._rows("SELECT * FROM message WHERE (Status='context' OR IFNULL(Direction,'')='out') AND SentAt>=? AND (ConversationId=? OR MailMetaJson LIKE ?) "
                         "ORDER BY SentAt LIMIT 50", (r['Since'], r.get('Thread'), f'%{hdr}%' if hdr else None)):
        if not inside(x) and any(a['OwedId'] == oid for a in _answers(store, x, f"m{x['MessageId']}")): return f"m{x['MessageId']}"
    return None


def _settle(store) -> None:
    """HIS MARK DONE OR CLOSE RESOLVES THE TASK'S ASKS (the owner, 2026-12-13), read off the close's own record (outcomes 'task.closed', his
    press) once for each ask asked before it: put down as his no, never counted as an answer that went. An agent's close is not his."""
    _table(store)
    on = f"x.Kind='task.closed' AND x.TargetKind='task' AND x.TargetId={_live('owed')} AND x.Actor IN ({','.join('?' * len(HIS))}) AND x.At>=owed.Since"
    try:
        with store.lock:
            n = store.cx.execute(f"UPDATE owed SET ClosedBy='owner', ClosedAt=(SELECT MIN(x.At) FROM outcome x WHERE {on}) WHERE ClosedAt IS NULL "
                                 f"AND OpenedBy='ask' AND EXISTS (SELECT 1 FROM outcome x WHERE {on})", (*HIS, *HIS)).rowcount
            store.cx.commit()
    except Exception as e: logger.debug(f'owed: closes not read - {e}'); return
    if n: store._poke('owed-changed')


# ── the roads in: each called by the one act that makes it so ─────────────────────────────────────────────────────────────────────────────
def asked(store, mid, tid=None, verdict=None) -> int | None:
    """A message triage just judged (store.add_route): a PERSON's ask of him opens a row - its stored class, triage's intent, and triage's
    own word that it waits on him (asks_owner). Never the owner's own mail. One already answered (read in late) opens closed."""
    v, m = verdict if isinstance(verdict, dict) else {}, store.get_message(mid) or {}
    if not m or own(m) or inside(m) or v.get('intent') not in ASKING or v.get('asks_owner') is False: return None
    from .categories import automated
    if automated({**m, 'SenderClass': v.get('sender_class') or m.get('SenderClass')}): return None
    who = str(m.get('FromEmail') or m.get('FromName') or '').strip().lower()
    if not who: return None
    oid = _open(store, 'ask', who, m.get('FromName') or m.get('FromEmail'), v.get('title') or m.get('Subject') or '', f'm{mid}', tid or m.get('TaskId'),
                int(mid), m.get('ConversationId'), m.get('SentAt'), str(v.get('due') or '')[:10] or None)      # ...by the day triage read in it
    if oid and (by := _answered(store, oid, get(store, oid))): _close(store, 'OwedId=?', (oid,), by)
    elif oid: store._poke('owed-changed')
    return oid


def went(store, m: dict, mid=None) -> int:
    """A message of his landed (store.add_message - his Sent read back, or a reply sent from here): the asks it answers are answered (_answers).
    A line only inside Taskuary answers nobody."""
    if not own(m) or inside(m) or not (ids := [r['OwedId'] for r in _answers(store, m)]): return 0
    return _close(store, f"OwedId IN ({','.join('?' * len(ids))})", tuple(ids), f'm{mid}' if mid else 'sent', _ts(m.get('SentAt')) or _now())


def sent_to(store, to, at, ref) -> int:
    """A card's send whose receipt came back (ledger.sent, `ref` 'rv<id>'): of the people it reached, the ask of the mail its card answers
    (_answers) - before its copy is read back from Sent. A send that names no card answers nobody."""
    to, rid = [str(a).strip().lower() for a in to or [] if '@' in str(a)], str(ref or '')[2:]
    if not to or not str(ref or '').startswith('rv') or not rid.isdigit(): return 0
    src = store._one('SELECT m.ConversationId FROM review rv JOIN message m ON m.MessageId=COALESCE(rv.AnswersMid, rv.MessageId) WHERE rv.ReviewId=?', (int(rid),)) or {}
    m = {'RecipientsJson': json.dumps({'to': to}), 'SentAt': at, 'ConversationId': src.get('ConversationId'), 'MailMetaJson': json.dumps({'review': int(rid)})}
    if not (ids := [r['OwedId'] for r in _answers(store, m)]): return 0
    return _close(store, f"OwedId IN ({','.join('?' * len(ids))})", tuple(ids), ref, at)


def promised(store, kind, who, name, what, ref, tid=None, mid=None, thread=None, since=None, due=None) -> int | None:
    """His promise to someone (`kind` 'promise': his own sent words; 'card': a card's words as they went), read once. Kept ON THE TASK IT WAS
    MADE ON - never a task of its own (the owner, 2026-12-12: "Instead of a promise being a new task, it should open the task the promise was
    on"): its due day is a check-back on that task, which wakes its agent there - one closed since comes back for it (checkback.due)."""
    who = str(who or '').strip().lower()
    # ...THE SAME WORDS READ TWICE ARE ONE PROMISE: a card's reply is read as it leaves, then its copy comes back from Sent and is read again -
    # known by the card it was sent from (channels.record_sent), never by the person and the day: another letter to them is another promise
    _table(store)
    rv = _meta(store.get_message(mid) or {}).get('review') if kind == 'promise' and mid else None
    if rv and (card := store._one("SELECT OwedId, Mid FROM owed WHERE OpenedBy='card' AND Ref=?", (f'rv{rv}',))):
        # ...its copy is that row's message from now on: a later mail the reading says delivers it closes it (delivered)
        if mid and not card.get('Mid'): store._exec('UPDATE owed SET Mid=? WHERE OwedId=?', (int(mid), card['OwedId']))
        return None
    oid = _open(store, kind, who, name, what, ref, tid, mid, thread, since, due)
    if not oid: return None
    store._poke('owed-changed')
    if tid: _keep(store, int(tid), oid, name or who, what, due)
    return oid


def check_what(who, what, due) -> str:
    date = f", due {due}" if due else ""
    return f"the promise to {who or 'them'} to {what or 'follow up'}{date}: see whether it went"


def _keep(store, tid: int, oid: int, who, what, due) -> None:
    """Its day as a check-back on the task, its own reason beside its agent's own and every other promise's - the earliest is the task's next
    (checkback); never on a stranger's task. Nothing else is written: the row is the record, read by the task's agent (lines)."""
    from . import checkback, general, origin
    t = store.get_task(tid) or {}
    if general.handles(t) and origin.of_task(store, tid)[0] != 'stranger':
        # A check on the task is not a deadline promised to the recipient: one with no day is checked soon. ...A PROMISE DUE TODAY IS CHECKED
        # LATER TODAY (Fable's review, 2026-12-14: one made after 07:00 for the same day was refused as a day gone, the refusal swallowed, and the
        # promise stood with no check-back): its day's end, or within the hour where that is already near
        now = datetime.now()
        when = 'in 5 minutes' if not due else due if str(due)[:10] != f'{now:%Y-%m-%d}' else 'today 5pm' if now.hour < 16 else 'in 1 hour'
        try: checkback.set_check(store, tid, when, check_what(who, what, due), 'promise', f'o{oid}')
        except ValueError as e: logger.debug(f'owed: no check-back for the promise on task {tid} - {e}')    # its day is already gone


def delivered(store, mid, by) -> int:
    "A later message of his delivered the promise made in message `mid` (sentjudge)."
    return _close(store, "OpenedBy IN ('promise','card') AND Mid=?", (int(mid),), f'm{by}')


def delivered_by(store, oids, ref) -> int:
    "A letter that went delivered these promises (asks.watch_reply: the reading of its words as it left said so)."
    oids = [int(o) for o in oids or []]
    return _close(store, f"OpenedBy<>'ask' AND OwedId IN ({','.join('?' * len(oids))})", tuple(oids), ref) if oids else 0


def not_owed(store, oid, actor: str = 'owner') -> dict:
    "His press on a row: not owed. Said back as what it changed; a row already closed is left as it was."
    r = get(store, oid)
    if not r: raise LookupError('nothing is owed under that id')
    if r.get('ClosedAt'): return {'ok': True, 'closed': False, 'row': r}
    _close(store, 'OwedId=?', (int(oid),), actor)
    store.audit('owed', int(oid), 'not_owed', actor, detail={'who': r['Who'], 'what': r['What'], 'task': r.get('TaskId')})
    return {'ok': True, 'closed': True, 'row': get(store, oid)}


# ── the roads out: the same line wherever it is read ──────────────────────────────────────────────────────────────────────────────────
def _live(o: str = 'o') -> str: return f'COALESCE((SELECT m.TaskId FROM message m WHERE m.MessageId={o}.Mid AND m.TaskId IS NOT NULL), {o}.TaskId)'
_LIVE = _live()


def rows(store, tid=None, open_: bool = True, since=None, kind=None) -> list:
    "The rows, oldest first, each on the task its message is on NOW (a message moved to another task takes its row with it)."
    _settle(store)
    w, a = [], []
    if open_: w.append('o.ClosedAt IS NULL')
    if tid is not None: w.append(f'{_LIVE}=?'); a.append(int(tid))
    if since: w.append('o.Since>=?'); a.append(_ts(since))
    if kind: w.append(f"o.OpenedBy IN ({','.join('?' * len(kind))})"); a += list(kind)
    return store._rows(f"SELECT o.*, {_LIVE} AS Task FROM owed o{' WHERE ' + ' AND '.join(w) if w else ''} ORDER BY o.Since, o.OwedId", tuple(a))


def get(store, oid) -> dict | None:
    _settle(store)
    return store._one(f'SELECT o.*, {_LIVE} AS Task FROM owed o WHERE o.OwedId=?', (int(oid),))


def waits(store, mid) -> bool:
    "Is the person who wrote message `mid` still owed an answer to it?"
    _settle(store)
    return bool(store._one("SELECT 1 FROM owed WHERE OpenedBy='ask' AND Mid=? AND ClosedAt IS NULL", (int(mid),)))


def unanswered(store, mid) -> bool:
    "Did message `mid`'s ask go without an answer - still owed, or put down by his close or his no (ClosedBy 'owner'), never by a reply?"
    _settle(store)
    return bool(store._one("SELECT 1 FROM owed WHERE OpenedBy='ask' AND Mid=? AND (ClosedAt IS NULL OR ClosedBy='owner')", (int(mid),)))


def line(r: dict, here: bool = True) -> str:
    """One row in words - the agent's context and the opening page say it alike. `here`: read on its own task ("Owed on this task")."""
    who = r.get('Name') or r.get('Who') or 'someone'
    due = f", due {_day(r['Due'])}" if r.get('Due') else ''
    if r['OpenedBy'] == 'ask':
        return (f"Owed on this task: {who}, asked {_day(r['Since'])}" if here else f"{who} asked {_day(r['Since'])}") \
               + (f' ("{r["What"]}")' if r.get('What') and not here else '') + due + ', not answered' + (f" [m{r['Mid']}]" if here and r.get('Mid') else '')
    return f"Promised {who} to {r.get('What') or 'answer'} on {_day(r['Since'])}{due}" + ('' if r.get('ClosedAt') else ', not delivered yet')


def lines(store, tid) -> list:
    "What is owed on task `tid`, as facts - [] when nothing is. A stranger's ask still held for his Trust is not its agent's to read."
    from . import origin
    try:
        rs = rows(store, tid); held = origin.withheld(store, tid) if rs else set()
        return [line(r) for r in rs if r.get('Mid') not in held]
    except Exception as e: logger.debug(f'owed: task {tid} not read - {e}'); return []


def opening(store, now: datetime = None) -> list:
    """THE OPENING PAGE'S ROWS (the owner, 2026-12-12: "Morning line is the opening page on the canvas, no new task for this"): the people
    waiting on him and the promises due today or before, each opening its task. A promise with no day stands here once no open task holds it.
    Never a stranger's ask held for his Trust: the hold is that task's own row. [] when nothing is owed."""
    from . import origin
    day, out, strange = (now or datetime.now()).strftime('%Y-%m-%d'), [], {}
    for r in rows(store):
        tid = r.get('Task')
        if tid and (strange.setdefault(tid, origin.of_task(store, tid)[0] == 'stranger')): continue
        t = store.get_task(tid) if tid else None
        # ...a promise shows on its day, or once nothing else holds it: no day, and no open task it is on
        if r['OpenedBy'] != 'ask' and (str(r['Due'])[:10] > day if r.get('Due') else t and t.get('Status') not in ('done', 'dropped')): continue
        out.append({'id': r['OwedId'], 'kind': 'asked' if r['OpenedBy'] == 'ask' else 'promised', 'who': r.get('Name') or r.get('Who'),
                    'what': r.get('What') or '', 'since': r['Since'], 'due': r.get('Due'), 'late': bool(r.get('Due') and str(r['Due'])[:10] < day),
                    'line': line(r, here=False), 'task': tid, 'ref': task_ref(tid) if tid else '', 'title': (t or {}).get('Title') or '',
                    'key': f'task:{tid}' if tid else (f"msg:{r['Mid']}" if r.get('Mid') else '')})
    return out


def migrate(store) -> int:
    "Nothing of the past is read in (the owner, 2026-12-13): what is owed starts from what arrives. -> 0, for the start that calls it."
    return 0


# ── the scores: plain queries on the ledger (evals) ───────────────────────────────────────────────────────────────────────────────────
def scores(store, days: int = DAYS, now: datetime = None, grace_hours: int = 48) -> dict:
    """The walk's five scores, each a count read off the ledger and the tasks - no model:
    dropped      open asks older than `grace_hours`, and promises past due, with nothing running on their task and no card waiting on him
    closed_loop  asks answered by a message to the asker, of all asks
    kept         promises delivered, of all promises
    repeats      tasks of one shape (context.shapes) beyond the first, and the shapes
    check_backs  task promises with their own scheduled or dispatched check, including undated commitments"""
    from . import cardqueue, context, workerstate
    now = now or datetime.now()
    since, late = (now - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S'), (now - timedelta(hours=grace_hours)).strftime('%Y-%m-%d %H:%M:%S')
    all_ = rows(store, open_=False, since=since)
    def idle(tid): return not tid or not (workerstate.on_task(tid, store) or not cardqueue.row_over(store, tid))
    dropped = [r for r in all_ if not r.get('ClosedAt') and idle(r.get('Task')) and (
        (r['OpenedBy'] == 'ask' and r['Since'] <= late) or (r['OpenedBy'] != 'ask' and r.get('Due') and str(r['Due'])[:10] < now.strftime('%Y-%m-%d')))]
    asks, proms = [r for r in all_ if r['OpenedBy'] == 'ask'], [r for r in all_ if r['OpenedBy'] != 'ask']
    pending = [r for r in proms if r.get('Task') and not r.get('ClosedAt')]
    has_schedule = store._one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='checkback'")
    checks = {(c['TaskId'], c['Reason']) for c in store._rows('SELECT TaskId, Reason FROM checkback')} if has_schedule else set()
    for event in store._rows("SELECT EntityId, Detail FROM audit WHERE EntityType='task' AND Action='check_back_handed' AND CreatedAt>=?", (since,)):
        try: checks.add((int(event['EntityId']), json.loads(event['Detail'])['reason']))
        except (ValueError, TypeError, KeyError): continue
    checked = [r for r in pending if (r['Task'], f"o{r['OwedId']}") in checks]
    groups = context.shapes(store, since)
    return {'dropped': len(dropped), 'dropped_rows': [line(r, here=False) for r in dropped],
            'closed_loop': [sum(1 for r in asks if str(r.get('ClosedBy') or '').startswith(('m', 'rv'))), len(asks)],
            'kept': [sum(1 for r in proms if str(r.get('ClosedBy') or '').startswith('m')), len(proms)],
            'repeats': [sum(len(g) - 1 for g in groups.values() if len(g) > 1), len(groups)],
            'check_backs': [len(checked), len(pending)]}
