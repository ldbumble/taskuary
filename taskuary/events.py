"""WHAT A TASK'S AGENT IS TOLD BETWEEN TURNS: THE EVENTS SINCE ITS CURSOR (design review change 2, 2026-11-23). Each fact is written ONCE,
where it happens - a message put on the task (store.arrive), his line taken by a turn (general.take_kept), a card's state (store._poke_review),
a press of his (store.audit), Taskuary's own note (general.to_agent), a turn that stopped before it answered - and every road reads them the
same way: the turn takes what is past its cursor (`take`), `render` says each in one fixed shape, and the cursor moves once the agent has
them (`commit`). Nothing is rebuilt from the stores each turn, so nothing is said twice, and nothing stale is said at all: a fact that
changed is a new event, never an old block read again.

One agent has the floor of a task, so one cursor per task: where two agents share it (debate.py) the cursor is the one's whose turn it is, the
other's kept with its conversation until its turn (`swap`) - so each hears his lines, the mail and the other's answers once, as events.
A conversation said afresh is told the task in full by its brief - the messages and lines are
in it - and the rest of what is past the cursor (cards, presses, notes) with it.

A card is the answer to the call that raised it: the call's own result says it is up, so a conversation that made the call hears only what
became of it - pressed, sent, failed, greyed - by the card's id, once (`render`, `own`)."""
import json, logging, threading, time, weakref

logger = logging.getLogger(__name__)

KINDS = ('message', 'said', 'agent', 'rest', 'card', 'press', 'note', 'stopped')
IN_BRIEF = ('message', 'said', 'agent')        # ...what a fresh conversation's brief already carries in full (general.prompt_parts)
HEAD = 'NEW ON THIS TASK, OLDEST FIRST:'


_NS, _NS_LOCK = [0], threading.Lock()
def _ns() -> int:
    "A clock-made key never made twice: Windows' clock ticks in milliseconds, and two notes in one tick were one key - the second dropped."
    with _NS_LOCK: _NS[0] = max(time.time_ns(), _NS[0] + 1); return _NS[0]


def add(store, tid: int, kind: str, key: str = None, **body) -> int | None:
    "Write one event on task `tid` -> its id, or None where `key` was written already (each fact once)."
    if kind not in KINDS: raise ValueError(f'not an event kind: {kind!r}')
    key = key or f'{kind}:{_ns()}'
    with store.lock:
        cur = store.cx.execute('INSERT OR IGNORE INTO event (TaskId, At, Kind, Key, Body) VALUES (?,?,?,?,?)',
                               (int(tid), time.time(), kind, key, json.dumps(body, default=str)))
        store.cx.commit()
    return cur.lastrowid if cur.rowcount else None


VERSION = 'agents_version'
def updated(store) -> None:
    """TASKUARY WAS UPDATED, A FACT EVERY AGENT WITH A TURN BEHIND IT HEARS AT ITS NEXT ONE (a live task, 2026-12-28: a site its tools were refused was
    opened to them by an update, and its agent went on answering "blocked" off its own chat, trying nothing). One event a task, the newest version's
    alone; it wakes nobody (wakes)."""
    from . import __version__
    if (was := store.get_setting(VERSION)) == __version__: return
    with store.lock:
        store.cx.execute("DELETE FROM event WHERE Key='updated'")
        store.cx.execute("INSERT INTO event (TaskId, At, Kind, Key, Body) SELECT DISTINCT TaskId, ?, 'note', 'updated', ? FROM chatlog WHERE Kind='turn'",
                         (time.time(), json.dumps({'update': True, 'text': f'updated{f" from {was}" if was else ""} to {__version__} since your last turn. '
                                                   'What a tool refused or could not do before that was the earlier version.'})))
        store.cx.commit()
    store.set_setting(VERSION, __version__, 'assistant')


def _safe(f):
    "A writer never breaks the act it records: the act is the fact, its event is how the agent hears of it."
    def go(*a, **k):
        try: return f(*a, **k)
        except Exception as e: logger.warning(f'events: {f.__name__} not written - {e}')
    return go


def top(store, tid: int) -> int:
    return (store._one('SELECT MAX(Id) AS m FROM event WHERE TaskId=?', (int(tid),)) or {}).get('m') or 0


# WHAT A TURN TAKES IS SETTLED IN ONE STEP, AS IT READS IT (the hand-over race, 2026-12-29): the events a held call's answer is made of are given
# to it as they are read (give), so no turn that begins before that answer arrived reads them too, and no cursor passes them; and a turn's end
# marks what stood when it began, never one held back then that was let go since (Upto.left: a held line he trusted mid-turn, an answer nobody read)
_GIVEN = weakref.WeakKeyDictionary()
def _given(store, tid) -> set: return _GIVEN.setdefault(store, {}).setdefault(int(tid), set())
def give(store, tid: int, read) -> list:
    "The events `read()` picks, on their way in a held call's answer from here: no turn's, until they are told (commit) or `untell` lets them go."
    with store.lock: rows = read(); _given(store, tid).update(e['id'] for e in rows); return rows


class Upto(int):
    "The newest event a turn takes, with the ones before it that were held back as it began (`left`)."
    left = frozenset()
def past(upto, i: int) -> bool: return i > (upto or 0) or i in getattr(upto, 'left', ())
def here(store, tid: int) -> Upto:
    with store.lock:
        upto = Upto(top(store, tid))
        upto.left = _held(store, tid, store._rows('SELECT Id, Kind, Body FROM event WHERE TaskId=? AND Id>? AND Id<=?', (int(tid), _cursor(store, tid)[0], upto)))
    return upto


def _cursor(store, tid: int) -> tuple[int, set]:
    r = store._one('SELECT Upto, Told FROM event_cursor WHERE TaskId=?', (int(tid),))
    return (r['Upto'], set(json.loads(r['Told'] or '[]'))) if r else (0, set())


def _body(r: dict) -> dict:
    try: b = json.loads(r.get('Body') or '{}')
    except ValueError: b = {}
    return b if isinstance(b, dict) else {}
def _row(r: dict) -> dict: return {**_body(r), 'id': r['Id'], 'at': r['At'], 'kind': r['Kind']}


def pending(store, tid: int, upto: int = None) -> list:
    "The events on task `tid` past its cursor (and up to `upto`) that no turn was handed yet, oldest first."
    at, told = _cursor(store, tid)
    rows = store._rows('SELECT * FROM event WHERE TaskId=? AND Id>? AND Id<=? ORDER BY Id', (int(tid), at, upto if upto is not None else 2 ** 62))
    held = _held(store, tid, rows) | getattr(upto, 'left', frozenset())
    return [_row(r) for r in rows if r['Id'] not in told and r['Id'] not in held]


def came_in(store, tid: int, after: int) -> list:
    "His lines and the messages on task `tid` written after event `after`, handed to a turn or not - never one held for a stranger's Trust."
    rows = store._rows("SELECT * FROM event WHERE TaskId=? AND Id>? AND Kind IN ('said','message') ORDER BY Id", (int(tid), after))
    held = _held(store, tid, rows)
    return [_row(r) for r in rows if r['Id'] not in held]


def _held(store, tid: int, rows) -> set:
    "The ids among `rows` no turn is handed now: a message held until he trusts its sender (origin.withheld), what a call's answer carries (give)."
    from .origin import withheld
    given = {r['Id'] for r in rows} & _given(store, tid)
    if not (w := withheld(store, tid) if any(r['Kind'] == 'message' for r in rows) else None): return given
    return given | {r['Id'] for r in rows if r['Kind'] == 'message' and _body(r).get('mid') in w}


def commit(store, tid: int, upto: int = None, ids=()) -> None:
    "The agent has them: the cursor moves to `upto`, and `ids` past it - handed to a turn at work (steer) - are kept as told."
    # ...READ, MERGED AND WRITTEN UNDER ONE LOCK (the Codex review, 2026-12-13): two turns handed things at once each read the cursor, and the
    # later write took the earlier one's ids away - those came back as untold, heard twice. The cursor never moves back.
    with store.lock:
        at, told = _cursor(store, tid); _given(store, tid).difference_update(ids)
        # ...A HELD LINE KEEPS ITS PLACE (origin.withheld): the cursor stops before it and what the turn was handed past it is kept as told, so
        # his Trust hands it to the next turn, once
        if upto and upto > at:
            rows = store._rows('SELECT Id, Kind, Body FROM event WHERE TaskId=? AND Id>? AND Id<=?', (int(tid), at, upto))
            if held := ({i for i in upto.left if i > at} if isinstance(upto, Upto) else _held(store, tid, rows)) - told - set(ids):
                ids, upto = {*ids, *(r['Id'] for r in rows if r['Id'] not in held)}, min(held) - 1
        at = max(at, upto or 0); told = {i for i in told | set(ids) if i > at}
        store.cx.execute('INSERT INTO event_cursor (TaskId, Upto, Told) VALUES (?,?,?) ON CONFLICT(TaskId) DO UPDATE SET Upto=MAX(Upto, excluded.Upto), Told=excluded.Told',
                         (int(tid), at, json.dumps(sorted(told))))
        store.cx.commit()


def untell(store, tid: int, ids) -> None:
    "Events handed over (commit `ids`, give) that never reached the agent - its turn died under them, its call had gone: untold again, the next turn's to hear."
    with store.lock:
        at, told = _cursor(store, tid); _given(store, tid).difference_update(ids)
        store.cx.execute('UPDATE event_cursor SET Told=? WHERE TaskId=?', (json.dumps(sorted(told - set(ids))), int(tid))); store.cx.commit()


def swap(store, tid: int, to=(0, ())) -> tuple:
    "The floor of a shared task passes: its cursor becomes the next agent's own (`to`, as this gave it back) -> the one that had it, to keep."
    with store.lock:
        at, told = _cursor(store, tid)
        store.cx.execute('INSERT OR REPLACE INTO event_cursor (TaskId, Upto, Told) VALUES (?,?,?)', (int(tid), to[0], json.dumps(sorted(to[1]))))
        store.cx.commit()
    return at, sorted(told)


def card_heard(store, tid: int, rid: int) -> bool:
    "Was card `rid`'s newest state handed to a turn (past the cursor, or told to a turn at work) - by a wake, or as a held call's answer?"
    e = store._one("SELECT Id FROM event WHERE TaskId=? AND Kind='card' AND Key LIKE ? ORDER BY Id DESC LIMIT 1", (int(tid), f'card:{int(rid)}:%'))
    at, told = _cursor(store, tid) if e else (0, ())
    return bool(e) and (e['Id'] <= at or e['Id'] in told)


def take(store, tid: int, fresh: bool = False, carried=(), upto: int = None, skip=()) -> tuple[str, int]:
    """(what this turn is told, the id to commit once the agent has it). `fresh`: a conversation said afresh, whose brief carries the
    messages and his lines. `carried`: message ids the turn's own words carry already (a passed-in mail's brief). `skip`: kinds the road
    hands over by words of its own (the waiting room's: his lines, the mail it passes in) - passed by, never said twice."""
    upto = here(store, tid) if upto is None else upto
    skip = set(skip) | (set(IN_BRIEF) if fresh else set())
    rows = [e for e in pending(store, tid, upto) if e['kind'] not in skip and not (e['kind'] == 'message' and e.get('mid') in set(carried))]
    # A message can arrive before Trust or before the connector fills in the recipients.
    # Resolve only messages this turn can hear, including events saved before this change.
    emails = [e for e in rows if e['kind'] == 'message' and str(e.get('channel')).lower() == 'email']
    if emails:
        from .origin import stranger
        from .outbound import visible_recipients, reply_audience
        restricted = stranger(store, tid)
        for e in emails:
            e.pop('audience', None)
            if restricted or e.get('elsewhere') or not e.get('mid'): continue
            m = store.get_message(e['mid'])
            if not m or m.get('TaskId') != tid: continue
            options = '' if e.get('own') or e.get('mine') else reply_audience(store, m)
            e['audience'] = '\n'.join(filter(None, (visible_recipients(m), options)))
    said = render(rows[-FRESH_N:] if fresh else rows, fresh)
    if said and any(e['kind'] == 'card' and e.get('state') not in ('pending', None) for e in rows):
        from . import batch
        if rest := batch.still_open(store, tid): said += f'\n\n{rest}'
    return said, upto
FRESH_N = 40                    # ...a brief said afresh carries the newest of them: the task's own record holds the rest
def wakes(store, tid: int, skip=()) -> bool:
    """Is there news on task `tid` worth a turn of its own? No card that only waits, or that he dismissed (locked rule 3), or was set aside: what moved
    the chat past it - his line, a message - is its own event."""
    idle = lambda e: e.get('mark') == 'dismissed' or e.get('state') in ('pending', 'set_aside') and not e.get('error')
    return bool(render([e for e in pending(store, tid) if e['kind'] not in skip and not (e['kind'] == 'card' and idle(e)) and not e.get('update')]))


def messages_after(store, tid: int, upto: int) -> set:
    "The message ids put on task `tid` after event `upto`: the next turn's to hear, never in this turn's brief as well."
    return {_row(r).get('mid') for r in store._rows("SELECT * FROM event WHERE TaskId=? AND Kind='message' AND Id>?", (int(tid), upto))}


def came_after(store, tid: int, rids) -> set:
    "The messages (their ids) the ledger took after the first of the cards `rids` was raised - by its own order, never a clock's second."
    first = [r['i'] for rid in rids if (r := store._one("SELECT MIN(Id) AS i FROM event WHERE TaskId=? AND Kind='card' AND Key LIKE ?", (int(tid), f'card:{int(rid)}:%'))) and r['i']]
    return messages_after(store, tid, min(first)) if first else set()


# ---- the one renderer: each event in its fixed shape, plain fact -------------------------------------------------------------------------

def _clock(at) -> str:
    from datetime import datetime
    return datetime.fromtimestamp(float(at)).strftime('%H:%M')


def _files(fs) -> str:
    from .general import with_files          # ...the one block a prompt names files in, so no door names them again (general.prompt_files)
    return with_files('', [str(f) for f in fs or ()])


def _flat(x, n: int = 0) -> str:
    "`x` on one line - cut to `n` only for a heading (a subject, a label): his words and the agent's are never cut."
    t = ' '.join(str(x or '').split())
    return t if not n or len(t) <= n else t[:n - 1] + '…'


def _message(e) -> str:
    from .terminal import fence, named
    where = ', '.join(x for x in (f"by {e['channel']}" if e.get('channel') else '', f"subject {fence(_flat(e['subject'], 140))}" if e.get('subject') else '') if x)
    if e.get('own'): head = f"The owner's own message on the thread, sent outside Taskuary (m{e.get('mid')}{', ' + where if where else ''})"
    elif e.get('mine'): head = f"The owner's ask (m{e.get('mid')})"
    else: head = f"Message from {named(e.get('who'), e.get('addr')) or 'someone'} (m{e.get('mid')}{', ' + where if where else ''})"
    if e.get('excerpt'): head += ' (excerpt)'
    if e.get('elsewhere'): head += f", filed on {e['elsewhere']}"
    text = str(e.get('text') or '')
    from .general import reply_line
    return f"{head}:\n" + ''.join(f'{r}\n' for r in [e.get('audience'), reply_line(e.get('parent'))] if r) + \
        f"{text if e.get('own') or e.get('mine') else fence(text)}" + _files(e.get('files'))


def _card(e) -> str:
    """One card's new state: ITS CARD'S OWN SENTENCE (card.view's words - the one the desk, the phone and the Assistant say; the owner,
    2026-12-02: "Yes, one wording"), then what only its agent needs beside it - whose decision it was (locked rule 2: his no is told as his
    own), what set it aside, the words that went or that wait, whom it went to, his answers."""
    from .kinds import OWNER_ACTORS
    s, by, note, st = e.get('status'), e.get('by') or '', _flat(e.get('note')), e.get('state') or ''
    # ...WHOSE PRESS IT WAS, read off the decision the event already holds - never a field of its own, so a card unchanged since an upgrade
    # writes no new event (Codex's review, 2026-12-16)
    his = by in OWNER_ACTORS and (e.get('mark') == 'approved' or st in ('pending', 'failed') and bool(e.get('error')))
    head = f"Card rv{e.get('rid')}" + (f" ({e['what']})" if e.get('what') else '')
    said = str(e.get('said') or s or 'changed')
    if e.get('back'): said += ' (up for his press again)'
    if e.get('mark') == 'dismissed': said += ' - he turned it down'                  # ...his no: card.view marks none of a taker's so
    if st in ('set_aside', 'withdrawn') and note: said += f' ({note})'
    if e.get('to'): said += f" Went to {', '.join(e['to'])}" + (f", copying {', '.join(e['cc'])}" if e.get('cc') else '') + '.'
    # ...a command his press ran that failed, as it ended - never "nothing of it was done" over a line that ran (shellgate.came_of)
    if e.get('ran'): said = f"The press ran its command, which failed: {e['ran']}"
    if e.get('answers'): said += f"\n{e['answers']}"
    if e.get('words'): said += f" Its words: {e['words']}"
    if e.get('file'): said += f" Its file: {e['file']} (this task's files)"
    if s == 'copied':
        from .shipped import prompt
        said += ' ' + prompt('teams-copy') + f' Copied text: "{_flat(e.get("final"))}"'
    elif e.get('final'): said += f" What {'went' if st == 'done' else 'he pressed Send on' if his else 'was to go'}{e.get('picked') or ''}: \"{_flat(e['final'])}\""
    # ...AND WHOSE PRESS IT WAS, FROM HIS DECISION ON THE ROW (the walk, 2026-12-16: told only "Sent the reply", the agent wrote him "Taskuary sent
    # the reply"): his press, said apart from whether it went
    if his: said += ' - by his press'
    if e.get('sent_message'):
        from .checkback import after_send
        said += ' ' + after_send()
    return f'{head}: {said}' + (f' - by {by}' if by in ('agent', 'assistant') and s != 'pending' else '')


def _ask(a: dict) -> str:
    """HIS ANSWER TO THE AGENT'S QUESTION, IN HIS WORDS (the owner, 2026-12-11) - the answer of the call that waits at its card (agenttools.came;
    the owner, 2026-12-18: questions hold like a card), or his next line where no call waits any more: what he picked or wrote on the card,
    each question by its words - never the card's id or its state."""
    rows = [f'"{_flat(q)}": {x or "(left empty)"}' for q, x in a['asked']]
    if a.get('line'): said = f"{a['who']} answered in his line:\n{a['line']}" + ('\nOn the card he picked:\n' + '\n'.join(rows) if rows else '')
    else: said = f"{a['who']} answered your question {rows[0]}" if len(rows) == 1 else f"{a['who']} answered your questions:\n" + '\n'.join(rows)
    return said + (f"\nWith his answer he attached: {', '.join(map(str, a['files']))}" if a.get('files') else '')


def _one(e) -> str:
    k = e['kind']
    if k == 'card' and e.get('ask'): return _ask(e['ask'])
    if k == 'message': return _message(e)
    if k == 'said': return f"The owner wrote in this chat:\n{e.get('text') or ''}" + _files(e.get('files'))
    if k == 'agent': return f"{e.get('who')} wrote in this chat:\n{__import__('taskuary.terminal', fromlist=['fence']).fence(e.get('text') or '')}"
    if k == 'rest': return f"{e.get('who')} agrees."
    if k == 'card': return _card(e)
    if k == 'press': return f"The owner {e.get('what') or 'pressed a button'}."
    if k == 'stopped':
        return '\n'.join(x for x in (f"{e['who'] + chr(39) + 's' if e.get('who') else 'Your'} last turn stopped before it answered ({_flat(e.get('why'), 300)}).",
                                     f"What it did before it stopped:\n{e['did']}" if e.get('did') else '', e.get('made') or '') if x)
    return f"Taskuary: {e.get('text') or ''}"


def render(rows: list, fresh: bool = False) -> str:
    """The events, each in its fixed shape under its time - '' with none. A card the agent raised itself in its turn is that tool call's own
    answer, so a conversation that made the call hears only what became of it; one said afresh hears it raised too."""
    rows = [e for e in rows if fresh or not (e['kind'] == 'card' and e.get('own') and e.get('state') in ('pending', 'set_aside', 'withdrawn') and not e.get('back') and not e.get('error'))]
    rows = [e for e in rows if not (e['kind'] == 'card' and e.get('ask') is False)]          # ...a question his line answered: his line is told, alone
    if not rows: return ''
    return '\n\n'.join([HEAD, *(f"[{_clock(e['at'])}] {_one(e)}" for e in rows)])


# ---- the writers, each called where its fact happens ---------------------------------------------------------------------------------------

def _mail_shown(store, m: dict) -> dict:
    "What the chat shows of it (general.mail_row): its words, and the line it answers or quotes."
    from .general import mail_row
    try: return mail_row(store, m, n=None)
    except Exception: return {'words': str(m.get('OwnText') or m.get('BodyText') or m.get('Subject') or '')}


@_safe
def arrived(store, mid: int, tid: int = None) -> None:
    """A message was put on task `tid` (store.arrive, the one writer of message.TaskId, or stored on it): one event on it - and, for the
    owner's own reply, one on every other open task on the same thread, which hears it as theirs too. A reply Taskuary sent on his press,
    come back from his Sent folder, is its card's event already (general.went_from_here): no message event."""
    m = store.get_message(mid)
    if not m or m.get('Status') in ('history', 'skipped') or str(m.get('Channel') or '') == 'report': return
    own = str(m.get('Direction') or 'in') == 'out' or m.get('Status') == 'context'
    from .general import subject_of, went_from_here
    ours = lambda t: own and went_from_here(store, t)(m)
    files = [a.get('Path') or a.get('Name') for a in store.list_attachments(mid) or [] if a.get('Path') or a.get('Name')]
    from .outbox import asked
    from .wrapup import from_owner
    mine = not own and from_owner(store, m)              # ...his ask, filed as the task's own row (New, the phone): his words, never fenced
    from .triage import both_ends
    r = _mail_shown(store, m)
    words = both_ends(r['words'], 3000)
    body = dict(mid=mid, who=asked(m) or m.get('FromName') or '', addr='' if asked(m) else m.get('FromEmail') or '', channel=m.get('Channel') or '', own=own, mine=mine,
                subject=subject_of(m),
                text=words, files=files[:8], **({'excerpt': True} if words != r['words'] else {}), **({'parent': r['reply']} if r.get('reply') else {}))
    if tid and not ours(tid): add(store, tid, 'message', f'message:{mid}', **body)
    if own and m.get('ConversationId'):
        from .store import task_ref
        for r in store._rows("SELECT DISTINCT t.TaskId FROM message t JOIN task k ON k.TaskId=t.TaskId WHERE t.ConversationId=? AND t.TaskId<>IFNULL(?,0) "
                             "AND k.Status NOT IN ('done','dropped')", (m['ConversationId'], tid)):
            if not ours(r['TaskId']) and not (tid and ours(tid)):
                add(store, r['TaskId'], 'message', f'message:{mid}', **body, **({'elsewhere': task_ref(tid)} if tid else {}))


@_safe
def said(store, tid: int, lines) -> None:
    "His lines a turn takes (general.take_kept): each one event, by the line's own comment id."
    for x in lines:
        if str(x.get('text') or '').strip() or x.get('files'):
            if add(store, tid, 'said', f"said:{x.get('id') or x.get('CommentId') or _ns()}", text=str(x.get('text') or ''), files=list(x.get('files') or [])):
                from . import presswait
                presswait.moved(store, tid)


@_safe
def answered(store, tid: int, who: str, text: str) -> None:
    "An agent of a shared task answered in its chat (general._file): one event, the other agent's to hear - the one that said it has it."
    if text.strip() and (i := add(store, tid, 'agent', who=who, text=text.strip())): commit(store, tid, ids=[i])


def rested(store, tid: int, who: str) -> None:
    "An agent of a shared task recorded that it agrees with the other's work (its `agree` tool): the fact that ends their exchange."
    if (i := add(store, tid, 'rest', who=who)): commit(store, tid, ids=[i])
def resting(store, tid: int, since: int) -> bool:
    "Did an agent record that (rested) after event `since` - in the turn that began there?"
    return bool(store._one("SELECT 1 AS x FROM event WHERE TaskId=? AND Kind='rest' AND Id>?", (int(tid), int(since or 0))))


@_safe
def came_under(store, tid: int) -> bool:
    "Is a message of another's, or his pick on a view, handed to no turn yet, one that came in between a card's raising and its settling - by the ledger's own order?"
    ms = [e['id'] for e in pending(store, tid) if e['kind'] == 'message' and not e.get('own') or e.get('view')]
    if not ms: return False
    span = {}
    for r in store._rows("SELECT Id, Key FROM event WHERE TaskId=? AND Kind='card'", (int(tid),)):
        lo, hi = span.get(k := r['Key'].split(':')[1], (r['Id'], r['Id'])); span[k] = (min(lo, r['Id']), max(hi, r['Id']))
    return any(lo < m < hi for m in ms for lo, hi in span.values())


@_safe
def card(store, r: dict) -> None:
    """A card's state as the store just wrote it (store._poke_review - every road that raises, presses, sends, greys or fails a card goes
    through there): one event per state it reaches, a state being what its event says (_state) - a draft rewritten in place, or a line added
    under its error, is the same state. A send still going out is no state yet."""
    if not r or not r.get('TaskId') or not r.get('ReviewId') or not (body := _state(store, r)): return
    from . import general, proposals
    tid, rid = int(r['TaskId']), int(r['ReviewId'])
    olds = [json.loads(x['Body']) for x in store._rows("SELECT Body FROM event WHERE TaskId=? AND Kind='card' AND Key LIKE ? ORDER BY Id", (tid, f'card:{rid}:%'))]
    # ...UP AGAIN only where it had stopped waiting (his live task, 2026-12-03: each card's second write, a beat after it was raised, read
    # "up for his press again" - it had never been anything else)
    came_back = bool(olds) and (olds[-1].get('state') != 'pending' or bool(olds[-1].get('error')))
    body['back'] = came_back and body['state'] == 'pending' and not body['error']
    # A receipt recorded before the follow-up hint was added is still the same delivery.
    if olds and _card(olds[-1]) == _card({**body, 'sent_message': olds[-1].get('sent_message')}): return
    # Older settled failures omitted the pressed edit. Enrich rereads without replaying an unchanged failure.
    if olds and body['state'] == 'failed' and body['final'] and not olds[-1].get('final'):
        if _card(olds[-1]) == _card({**body, 'final': '', 'picked': ''}): return
    # ...ITS OWN CALL'S, where a turn at work wrote it - NEVER WHAT AN INPUT GREYED (walk 25, 2026-11-26: his press marks the task at work before
    # his line is heard, so the greying that line did was filed as the turn's own and never said - it answered "waiting for your Send" over a
    # greyed card): that is the input's doing, told to the turn the input begins
    add(store, tid, 'card', f'card:{rid}:{len(olds)}:{_card(body)[:200]}', **body, own=general.at_work(store, tid) and not proposals.greyed_by_input(r))


def stands(store, rids) -> str:
    """THE CARDS `rids` AS THEIR RECORDS STAND NOW, each in the one sentence its event says it in (_card) - what a call held at them is answered
    where its wait ended with none of them settled for it to hear (a run that replaced them, a restart, its turn over): never what the call
    said as it raised them."""
    return '\n'.join(_card(b) for r in map(store.get_review, rids) if r and (b := _state(store, r)))


def _state(store, r: dict) -> dict | None:
    "What card row `r` is now, as its event holds it - None for one that is no state yet (a send still going out; a reply nobody wrote)."
    from . import card, proposals
    from .cardqueue import _pressed, _words, went, what
    from .conversation import unwritten
    # ...what became of it, never whether it waits on him now (view's `waits`/`lit`): the task's off-table - every pending card judged moved past
    # or queued, the chat's inputs and holds read for it - was read for each card event a press wrote (release-40 CI: a Dismiss ran 318 statements)
    if card.state_of(r) == 'pressed' or r.get('Status') == 'held' or unwritten(r): return None
    v = card.view(store, r, off=())
    tid, rid = int(r['TaskId']), int(r['ReviewId'])
    try: label = what(store, {'rids': [rid], 'rows': [r]}, True)
    except Exception: label = ''
    # ...EXACTLY WHAT WENT, ALWAYS (the walk, 2026-12-07: he picked one of two versions of a reply, the held call heard only "Sent the reply to
    # Marcus", and its agent told him "whichever you chose on the card"): the words his press sent - or that he pressed Send on and that did
    # not go - on every card with words, changed by him or not; a version he picked, by its label
    pressed = v['mark'] == 'approved' or v['state'] in ('pending', 'failed') and v['error']
    final = r.get('FinalText') if v['mark'] == 'copied' else went(r) if pressed else ''
    answers = proposals.answered(_pressed(r).get('result')) if r.get('Kind') == 'action' else ''     # ...a questions card's: each answer whole
    # ...one his own line set aside says no why: his line is told as its own, once (locked rule 4), never again inside the card's
    by_line = proposals.greyed_by_line(store, r)
    # ...AND THE FILE IT CARRIED, BY ITS NAME IN THE TASK'S FILES (the real loop, 2026-12-13: propose made a WebM the MP4 a network takes, nobody
    # told the agent, and asked for "the mp4 in that folder" it told him none was there and searched elsewhere): what Taskuary made is said
    try: d = json.loads(r.get('DraftText') or '{}') if r.get('Kind') == 'action' else {}
    except (TypeError, ValueError): d = {}
    f = d.get('image') if isinstance(d, dict) else None
    return dict(**({'file': f} if isinstance(f, str) and f else {}), **_asked(store, r), rid=rid, what=label, status=r.get('Status'), state=v['state'], mark=v['mark'], said=v['words'], note='' if by_line else v['aside'], by=r.get('DecidedBy'),
                final=final, picked=_picked(r, final), error=bool(v['error']), **({'answers': answers} if answers else {}), words=_words(r) if v['state'] == 'pending' else '',
                back=False, **_went(store, r, v),
                **({'sent_message': True} if card.sent(r) and r.get('Kind') != 'action' and not r.get('Batch') else {}),
                # ...and a command his press ran that failed, as it ended: its exit code, its folder, the end of what it printed (shellgate.came_of)
                **({'ran': x} if v['state'] == 'failed' and r.get('Kind') == 'action' and (x := __import__('taskuary.shellgate', fromlist=['x']).failed_as(store, r)) else {}))


def _asked(store, r: dict) -> dict:
    """{ask: what he answered on the agent's questions card `r` (_ask) - where his typed line answered it, only what he picked on the card (his line
    is told as itself)} - False where nothing of it is told: his line answered it all, no call waiting;
    {} for any other card, or a question he turned down or that was set aside."""
    from . import card
    from .cardqueue import _pressed
    if not card.asked(r): return {}
    if r.get('Status') not in ('approved', 'edited'): return {}
    got = _pressed(r).get('result') or {}
    rows = [a for a in got.get('answers') or [] if isinstance(a, dict) and (a.get('picked') or not got.get('by_line'))]
    line = str((got.get('line') or {}).get('text') or '') if isinstance(got.get('line'), dict) else ''       # ...a call waited at it: its answer
    if not rows and not line: return {'ask': False}          # ...his line answered it all: told as that line
    name = ' '.join(str(store.owner().get('owner') or '').split())
    who = name.split()[0] if name and name.casefold() != 'the owner' else 'The owner'
    return {'ask': {'who': who, 'asked': [(a.get('question'), str(a.get('answer') or '').strip()) for a in rows],
                    'files': got.get('files') or [], **({'line': line} if line else {})}}


def _picked(r: dict, final: str) -> str:
    "' (the version he picked, \"Friday\")' where the words that went are one of the versions its agent gave (store.set_review_versions) - else ''."
    try: vs = json.loads(r.get('Versions') or '[]') or []
    except (TypeError, ValueError): vs = []
    return next((f" (the version he picked, \"{_flat(v.get('label'), 80)}\")" for v in vs if final and str(v.get('text') or '').split() == final.split()), '')


def _went(store, r: dict, v: dict) -> dict:
    "Whom a sent letter went to, as its envelope says it after the send - {to, cc} - else nothing."
    if v['mark'] != 'approved' or r.get('Kind') == 'action': return {}
    try: d = json.loads(r.get('Deliver') or '{}') or {}
    except (TypeError, ValueError): return {}
    ls = lambda x: [str(a) for a in (x if isinstance(x, list) else [x] if x else [])]
    return {'to': ls(d.get('to')), 'cc': ls(d.get('cc'))} if isinstance(d, dict) else {}


@_safe
def audited(store, et: str, eid, action: str, actor: str, detail) -> None:
    """A row of the audit that is a fact for the agent (store.audit): a press of his on the task (general.PRESSES), and a proposal of its own
    that was never put on a card."""
    if et != 'task' or not eid: return
    from . import general
    from .processing_unread import OWNER_ACTORS
    try: d = json.loads(detail) if isinstance(detail, str) else (detail or {})
    except ValueError: d = {}
    d = d if isinstance(d, dict) else {}
    if action == 'proposal_refused' and d.get('unheard'):
        from .proposals import refusal_line
        return add(store, eid, 'note', text=f"what you proposed ({d.get('action') or 'the proposal'}) was not put on a card - {refusal_line(d.get('why') or '')}")
    # ...A REOPEN NOT HIS - mail on its thread, a check-back, a failed check - IS A FACT IN ITS PLACE, after the close it undid (walk 15: a resend
    # reopened a task he had just marked done, and its agent, the mail in its brief, was told only the close and said "I've closed this out")
    if action == 'reopen' and actor not in OWNER_ACTORS:
        by = f"{d['by']}'s message" + (f" (m{d['mid']})" if d.get('mid') else '') if d.get('by') else ''
        return add(store, eid, 'note', text=f"The task was reopened{' by ' + by if by else ''}" + (f" - {d['why']}" if d.get('why') else '') + '.')
    # ...A REOPEN HIS TYPED LINE MADE IS SAID BY THAT LINE (general.QUIET's reopened_by_typing): the store's own `reopened` row, written by
    # the same write, right after it, is no press of his
    typed = lambda: [r['Action'] for r in store._rows("SELECT Action FROM audit WHERE EntityType='task' AND EntityId=? AND Action IN ('reopened','reopen','reopened_by_typing') "
                                                      "ORDER BY Id DESC LIMIT 2", (eid,))][1:] == ['reopened_by_typing']
    if actor not in OWNER_ACTORS or action not in general.PRESSES or d.get('review') or action == 'reopened' and typed(): return
    add(store, eid, 'press', what=general.PRESSES[action](d))


def note(store, tid: int, text: str) -> int | None:
    "Taskuary's own word to the agent (general.to_agent): a hand-over closed, a sign-in done, a landing."
    if not (i := add(store, tid, 'note', text=str(text or '').strip()) if str(text or '').strip() else None): return None
    from . import presswait
    presswait.moved(store, tid); return i         # ...a call held at a card this settles hears it now (said's rule), not at its 30 s recheck
