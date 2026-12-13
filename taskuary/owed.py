"""WHAT IS OWED, AND TO WHOM: one ledger kept by plain code (the owner approved the design, 2026-12-12).

Measured on a real store over thirty days: a second person's ask on a task was never answered because the first asker was; a fix went live and
the person who reported it was last told "pending deployment"; "checking.." went to someone and nobody came back to them. Each road that asked
"was a reply sent after their message?" read it its own way - per THREAD, by its last word - so an answer to one person on a thread counted as
an answer to everyone on it, and a promise lived as a line nothing acted on. Here it is one row per thing owed, kept by the acts themselves:

  OPENS   'ask'      a person's message that triage, reading it as it arrived, called an ask of him (no new model call; a system, a list, a
                     no-reply address opens nothing - the stored sender class)
          'promise'  his own sent words read once as a promise (sentjudge, the one reading of what he sent)
          'card'     a card's sent words read once as a promise as they left (asks.watch_reply) - the agent's "pending X", said to the person
  CLOSES  'ask'      a message goes TO THAT PERSON after it (their address on it; a chat line with no addresses answers its own chat)
          a promise  the message that delivers it (sentjudge's `delivers`)
          any        his "Not owed" on the opening page
  Closing a task closes none of its rows: the person is still owed.

A row's due day is a check-back on the task it was made on (checkback.set_check - one on a closed task reopens it), never a task of its own.
It feeds facts, never instructions: the lines of a task (memory.of_task, the one block every road hands its agent) and the opening page."""
import json, re
from datetime import datetime, timedelta
from loguru import logger
from .store import _now, task_ref

ASKING = ('task', 'reply_only')          # triage's intents that want something of him (assistant.ASKING reads this)
KINDS = ('ask', 'promise', 'card')
MIGRATED = 'owed_ledger_v1'               # the setting that says the open asks, the open promises and the old promise lines were read in once
DAYS = 30                                 # how far back the one read-in looks
_ADDR = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')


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
    _table(store)
    with store.lock:
        n = store.cx.execute(f'UPDATE owed SET ClosedAt=?, ClosedBy=? WHERE ClosedAt IS NULL AND {where}', (_ts(at) or _now(), by, *args)).rowcount
        store.cx.commit()
    if n: store._poke('owed-changed')
    return n


def _answered(store, who: str, thread, since) -> str | None:
    "The ref of a message of his that went to `who` after `since` (by address; a chat line by its chat) - None when nothing went."
    q = ("SELECT MessageId, RecipientsJson, ConversationId FROM message WHERE (Status='context' OR IFNULL(Direction,'')='out') "
         "AND IFNULL(Channel,'')<>'own' AND SentAt>=? AND (lower(IFNULL(RecipientsJson,'')) LIKE ? OR ConversationId=?) ORDER BY SentAt LIMIT 50")
    for m in store._rows(q, (_ts(since), f'%{who}%', thread or '')):
        to = _addrs(m)
        if (who in to) or (not to and thread and m.get('ConversationId') == thread): return f"m{m['MessageId']}"
    from . import ledger
    hit = next((r for r in ledger.rows(store, kind='sent', since=_ts(since), limit=200) if who in (r.get('detail') or {}).get('to', []) + (r.get('detail') or {}).get('cc', [])), None)
    return hit and hit['Ref']


# ── the roads in: each called by the one act that makes it so ─────────────────────────────────────────────────────────────────────────────
def asked(store, mid, tid=None, verdict=None) -> int | None:
    """A message triage just judged (store.add_route): a PERSON's ask of him opens a row - its stored class, triage's intent, and triage's
    own word that it waits on him (asks_owner). Never the owner's own mail. One already answered (read in late) opens closed."""
    v, m = verdict if isinstance(verdict, dict) else {}, store.get_message(mid) or {}
    if not m or own(m) or v.get('intent') not in ASKING or v.get('asks_owner') is False: return None
    from .categories import automated
    if automated({**m, 'SenderClass': v.get('sender_class') or m.get('SenderClass')}): return None
    who = str(m.get('FromEmail') or m.get('FromName') or '').strip().lower()
    if not who: return None
    oid = _open(store, 'ask', who, m.get('FromName') or m.get('FromEmail'), v.get('title') or m.get('Subject') or '', f'm{mid}', tid or m.get('TaskId'),
                int(mid), m.get('ConversationId'), m.get('SentAt'), str(v.get('due') or '')[:10] or None)      # ...by the day triage read in it
    if oid and (by := _answered(store, who, m.get('ConversationId'), m.get('SentAt'))): _close(store, 'OwedId=?', (oid,), by)
    elif oid: store._poke('owed-changed')
    return oid


def went(store, m: dict, mid=None) -> int:
    """A message of his landed (store.add_message - his Sent read back, or a reply sent from here): every ask of the people it went to,
    asked before it, is answered. A chat line with no addresses answers its own chat."""
    if not own(m) or m.get('Channel') == 'own': return 0
    to, at, cid = _addrs(m), _ts(m.get('SentAt')) or _now(), m.get('ConversationId')
    by = f'm{mid}' if mid else 'sent'
    if to: return _close(store, f"OpenedBy='ask' AND Since<=? AND Who IN ({','.join('?' * len(to))})", (at, *to), by, at)
    return _close(store, "OpenedBy='ask' AND Since<=? AND Thread=?", (at, cid), by, at) if cid else 0


def sent_to(store, to, at, ref) -> int:
    "A card's send whose receipt came back (ledger.sent): the people it reached are answered, before its copy is read back from Sent."
    to = [str(a).strip().lower() for a in to or [] if '@' in str(a)]
    return _close(store, f"OpenedBy='ask' AND Since<=? AND Who IN ({','.join('?' * len(to))})", (_ts(at) or _now(), *to), ref, at) if to else 0


def promised(store, kind, who, name, what, ref, tid=None, mid=None, thread=None, since=None, due=None, why: str = '') -> int | None:
    """His promise to someone (`kind` 'promise': his own sent words; 'card': a card's words as they went), read once. Kept ON THE TASK IT WAS
    MADE ON - never a task of its own (the owner, 2026-12-12: "Instead of a promise being a new task, it should open the task the promise was
    on"): its due day is a check-back on that task, which wakes its agent there - one closed since comes back for it (checkback.due)."""
    who, at = str(who or '').strip().lower(), _ts(since) or _now()
    # ...THE SAME WORDS READ TWICE ARE ONE PROMISE: a card's reply is read as it leaves, then its copy comes back from Sent and is read again
    _table(store)
    if kind == 'promise' and tid and (card := store._one("SELECT OwedId, Mid FROM owed WHERE OpenedBy='card' AND TaskId=? AND Who=? AND Since>=? AND Since<=?",
                                                         (int(tid), who, _ts(datetime.fromisoformat(at) - timedelta(days=1)), at))):
        # ...its copy is that row's message from now on: a later mail the reading says delivers it closes it (delivered)
        if mid and not card.get('Mid'): store._exec('UPDATE owed SET Mid=? WHERE OwedId=?', (int(mid), card['OwedId']))
        return None
    oid = _open(store, kind, who, name, what, ref, tid, mid, thread, since, due)
    if not oid: return None
    store._poke('owed-changed')
    if tid: _keep(store, int(tid), name or who, what, due, why)
    return oid


def check_what(who, what, due) -> str: return f"the promise to {who or 'them'} to {what or 'follow up'}, due {due}: see whether it went"


def _keep(store, tid: int, who, what, due, why: str = '') -> None:
    """Its day as a check-back on the task - never over one its agent set itself, never on a stranger's task. Where there is no day, or no
    check-back can be set, one line on the task says what is owed there."""
    from . import checkback, general, origin
    t = store.get_task(tid) or {}
    if due and general.handles(t) and not checkback.of_task(t) and origin.of_task(store, tid)[0] != 'stranger':
        try: checkback.set_check(store, tid, due, check_what(who, what, due), 'promise'); return
        except ValueError as e: logger.debug(f'owed: no check-back for the promise on task {tid} - {e}')    # its day is already gone
    store.add_comment(tid, 'promise', 'agent', f"You told {who or 'them'} you would {what or 'follow up'}" + (f' by {due}' if due else '')
                      + f". Kept on this task{', ' + why if why else ''}.")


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
_LIVE = 'COALESCE((SELECT m.TaskId FROM message m WHERE m.MessageId=o.Mid AND m.TaskId IS NOT NULL), o.TaskId)'


def rows(store, tid=None, open_: bool = True, since=None, kind=None) -> list:
    "The rows, oldest first, each on the task its message is on NOW (a message moved to another task takes its row with it)."
    _table(store)
    w, a = [], []
    if open_: w.append('o.ClosedAt IS NULL')
    if tid is not None: w.append(f'{_LIVE}=?'); a.append(int(tid))
    if since: w.append('o.Since>=?'); a.append(_ts(since))
    if kind: w.append(f"o.OpenedBy IN ({','.join('?' * len(kind))})"); a += list(kind)
    return store._rows(f"SELECT o.*, {_LIVE} AS Task FROM owed o{' WHERE ' + ' AND '.join(w) if w else ''} ORDER BY o.Since, o.OwedId", tuple(a))


def get(store, oid) -> dict | None:
    _table(store)
    return store._one(f'SELECT o.*, {_LIVE} AS Task FROM owed o WHERE o.OwedId=?', (int(oid),))


def waits(store, mid) -> bool:
    "Is the person who wrote message `mid` still owed an answer to it?"
    _table(store)
    return bool(store._one("SELECT 1 FROM owed WHERE OpenedBy='ask' AND Mid=? AND ClosedAt IS NULL", (int(mid),)))


def line(r: dict, here: bool = True) -> str:
    """One row in words - the agent's context and the opening page say it alike. `here`: read on its own task ("Owed on this task")."""
    who = r.get('Name') or r.get('Who') or 'someone'
    due = f", due {_day(r['Due'])}" if r.get('Due') else ''
    if r['OpenedBy'] == 'ask':
        return (f"Owed on this task: {who}, asked {_day(r['Since'])}" if here else f"{who} asked {_day(r['Since'])}") \
               + (f' ("{r["What"]}")' if r.get('What') and not here else '') + due + ', not answered'
    return f"Promised {who} to {r.get('What') or 'answer'} on {_day(r['Since'])}{due}" + ('' if r.get('ClosedAt') else ', not delivered yet')


def lines(store, tid) -> list:
    "What is owed on task `tid`, as facts - [] when nothing is."
    try: return [line(r) for r in rows(store, tid)]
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


# ── read in once ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def migrate(store) -> int:
    """The asks and promises open in the last DAYS, and the promise lines LEARNED.md's old bookkeeping kept (learned_line, reader 'promises' -
    lines nothing acted on since the memory moved to its three stores on 2026-11-23), read into the ledger once. Idempotent. -> rows opened."""
    if store.get_setting(MIGRATED): return 0
    _table(store)
    since, n = (datetime.now() - timedelta(days=DAYS)).strftime('%Y-%m-%d %H:%M:%S'), 0
    try:
        for r in store._rows("SELECT r.MessageId, r.TaskId, r.VerdictJson FROM route r JOIN message m ON m.MessageId=r.MessageId WHERE r.VerdictJson IS NOT NULL "
                             "AND m.SentAt>=? AND r.RouteId=(SELECT MAX(x.RouteId) FROM route x WHERE x.MessageId=r.MessageId AND x.VerdictJson IS NOT NULL)", (since,)):
            try: v = json.loads(r['VerdictJson'])
            except (TypeError, ValueError): continue
            n += bool(asked(store, r['MessageId'], r.get('TaskId'), v))
        for p in store.open_promises(since):
            v = store.sent_verdict(p['MessageId'])
            store.put_sent_verdict(p['MessageId'], p.get('ConversationId'), v.get('AsksThem'), 1, v.get('What'), v.get('Due'), v.get('JudgedBy')); n += 1
        if store._one("SELECT name FROM sqlite_master WHERE type='table' AND name='learned_line'"):
            for l in store._rows("SELECT Key, Text, OwnerText, UpdatedAt FROM learned_line WHERE Reader='promises' "
                                 "AND IFNULL(Status,'') NOT IN ('wrong','forgotten','closed','retired','replaced','dropped')"):
                text = ' '.join(str(l.get('OwnerText') or l.get('Text') or '').split())
                if text: n += bool(_open(store, 'promise', next(iter(_ADDR.findall(text)), '').lower(), '', text, f"lrn:{l['Key']}", since=l.get('UpdatedAt')))
        store._exec("DELETE FROM ledger WHERE Kind='promise'") if store._one("SELECT name FROM sqlite_master WHERE type='table' AND name='ledger'") else None
        store.set_setting(MIGRATED, _now(), 'migrate')         # ...the ledger's promise rows were these promises' copies: what is owed lives here
    except Exception as e: logger.warning(f'owed: the ledger was not read in yet - {e}')
    return n


# ── the scores: plain queries on the ledger (evals) ───────────────────────────────────────────────────────────────────────────────────
def scores(store, days: int = DAYS, now: datetime = None, grace_hours: int = 48) -> dict:
    """The walk's five scores, each a count read off the ledger and the tasks - no model:
    dropped      open asks older than `grace_hours`, and promises past due, with nothing running on their task and no card waiting on him
    closed_loop  asks answered by a message to the asker, of all asks
    kept         promises delivered, of all promises
    repeats      tasks of one shape (context.shapes) beyond the first, and the shapes
    check_backs  promises with a day whose task holds a check-back or had one fire, of all promises with a day"""
    from . import cardqueue, context, workerstate
    now = now or datetime.now()
    since, late = (now - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S'), (now - timedelta(hours=grace_hours)).strftime('%Y-%m-%d %H:%M:%S')
    all_ = rows(store, open_=False, since=since)
    def idle(tid): return not tid or not (workerstate.on_task(tid, store) or not cardqueue.row_over(store, tid))
    dropped = [r for r in all_ if not r.get('ClosedAt') and idle(r.get('Task')) and (
        (r['OpenedBy'] == 'ask' and r['Since'] <= late) or (r['OpenedBy'] != 'ask' and r.get('Due') and str(r['Due'])[:10] < now.strftime('%Y-%m-%d')))]
    asks, proms = [r for r in all_ if r['OpenedBy'] == 'ask'], [r for r in all_ if r['OpenedBy'] != 'ask']
    dated = [r for r in proms if r.get('Due') and r.get('Task')]
    fired = {a['EntityId'] for a in store._rows("SELECT DISTINCT CAST(EntityId AS INTEGER) EntityId FROM audit WHERE EntityType='task' AND Action IN ('check_back','reopen') AND CreatedAt>=?", (since,))}
    checked = [r for r in dated if (store.get_task(r['Task']) or {}).get('CheckBackAt') or r['Task'] in fired]
    groups = context.shapes(store, since)
    return {'dropped': len(dropped), 'dropped_rows': [line(r, here=False) for r in dropped],
            'closed_loop': [sum(1 for r in asks if str(r.get('ClosedBy') or '').startswith(('m', 'rv'))), len(asks)],
            'kept': [sum(1 for r in proms if str(r.get('ClosedBy') or '').startswith('m')), len(proms)],
            'repeats': [sum(len(g) - 1 for g in groups.values() if len(g) > 1), len(groups)],
            'check_backs': [len(checked), len(dated)]}
